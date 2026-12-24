import re
import os,secrets,sqlite3,hashlib,hmac,time,threading,json,base64,io,traceback
from datetime import datetime,timedelta
from contextlib import contextmanager
from fastapi import FastAPI,Request,Response,HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from PIL import Image,ImageOps
from openpyxl import Workbook
os.environ['TZ']='Asia/Shanghai'
time.tzset()
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
DB=os.getenv('LF_DB','data/site.db')
@contextmanager
def db():
    con=sqlite3.connect(DB,timeout=10)
    con.row_factory=sqlite3.Row
    try:
        with con: yield con.execute
    finally: con.close()
def now(): return int(time.time())
def dt(t): return datetime.fromtimestamp(t)
def stamp(d): return int(d.timestamp())
def check(ok,msg='无权限',status=400):
    if not ok: raise HTTPException(status,msg)
def digest(p,s):
    return hashlib.pbkdf2_hmac('sha256',p.encode(),s,600000)
def password(p):
    check(isinstance(p,str) and 8<=len(p)<=128,'密码需为 8 至 128 位')
    s=os.urandom(16)
    return s,digest(p,s)
def invite_key(code):
    return 'sha256:'+hashlib.sha256(code.encode()).hexdigest()
def init():
    with db() as q:
        q('create table if not exists users(id integer primary key,name text unique collate nocase,s blob,p blob,admin int default 0,disabled int default 0,avatar blob)')
        q('create table if not exists sessions(token text primary key,uid int,expires int)')
        q('create table if not exists work(id integer primary key,uid int,a int,b int)')
        q('create unique index if not exists active on work(uid) where b is null')
        q('create index if not exists starts on work(a)')
        q('create table if not exists board(k text primary key,a int,b int,posted int)')
        q('create table if not exists audit(t int,actor text,event text)')
        q("create table if not exists invites(id integer primary key,code text unique,created int,issuer int,used_by int unique,closed int)")
        for old in q("select id,code from invites where code is not null and code not like 'sha256:%'").fetchall():
            q('update invites set code=? where id=?',(invite_key(old['code']),old['id']))
        q('create table if not exists failures(k text,t int)')
        if not q('select 1 from users').fetchone():
            p=secrets.token_urlsafe(15)
            with open(os.path.join(os.path.dirname(DB),'initial-password'),'w') as f: f.write(p)
            q("insert into users(name,s,p,admin) values('admin',?,?,1)",password(p))
def publish(t):
    day=(dt(t)-timedelta(hours=3)).replace(hour=0,minute=0,second=0,microsecond=0)
    m=day.replace(day=1)
    with db() as q:
        for k,a,b in [('day',day-timedelta(days=1),day),('month',(m-timedelta(days=1)).replace(day=1),m)]:
            q('insert into board values(?,?,?,?) on conflict(k) do update set a=excluded.a,b=excluded.b,posted=excluded.posted where board.a<>excluded.a',(k,stamp(a),stamp(b),t))
def loop():
    while True:
        try: publish(now())
        except Exception: traceback.print_exc()
        time.sleep(1)
@app.on_event('startup')
def startup():
    init()
    publish(now())
    threading.Thread(target=loop,daemon=True).start()
@app.get('/')
def home(): return FileResponse('static/index.html',headers={'Cache-Control':'no-store'})
app.mount('/static',StaticFiles(directory='static'))
def user(q,r):
    u=q('select users.* from users join sessions on uid=id where token=? and expires>? and disabled=0',(r.cookies.get('lf',''),now())).fetchone()
    check(u,'请先登录',401)
    return u
@app.get('/avatar/{uid}')
def avatar(uid:int,request:Request):
    with db() as q:
        user(q,request)
        row=q('select avatar from users where id=?',(uid,)).fetchone()
        check(row and row[0],'无头像',404)
        return Response(row[0],media_type='image/jpeg',headers={'Cache-Control':'private, max-age=60'})
def rank(q,a,b,t,custom=False):
    if custom:
        span='min(coalesce(w.b,?),?)-max(w.a,?)'
        where='w.a<? and coalesce(w.b,?)>?'
        args=(t,b,a,b,t,a)
    else:
        span='coalesce(w.b,?)-w.a'
        where='w.a>=? and w.a<?'
        args=(t,a,b)
    return [dict(i) for i in q(f'''select u.id,u.name,u.avatar is not null pic,sum({span}) total,
        max(w.b is null and ?>= ?) live from work w join users u on u.id=w.uid
        where {where} group by u.id order by total desc,u.id''',args[:3]+(b,t)+args[3:] if custom else (t,t,t,a,b))]
def activity(q,t,uid):
    day=dt(t).replace(hour=0,minute=0,second=0,microsecond=0)
    month=stamp(day.replace(day=1))
    start=stamp(day)
    active=[dict(row) for row in q('''select u.id,u.name,u.avatar is not null pic,w.a,w.id record_id
        from work w join users u on w.uid=u.id where w.b is null order by w.a,u.id''')]
    totals=q('''select w.uid,u.name,u.avatar is not null pic,max(w.b is null) live,sum(coalesce(w.b,?)-w.a) total,
        sum(case when w.a>=? then coalesce(w.b,?)-w.a else 0 end) today
        from work w join users u on w.uid=u.id where w.a>=?
        group by w.uid order by total desc,w.uid''',(t,start,t,month)).fetchall()
    return dict(active=active,today=sum(r['today'] for r in totals),
        monthly=[dict(id=r['uid'],name=r['name'],pic=r['pic'],live=r['live'],total=r['total']) for r in totals],
        leader=totals[0]['name'] if totals else None,
        mine=next((r['total'] for r in totals if r['uid']==uid),0),
        day=start,month=month)

def excel(rows):
    wb=Workbook()
    ws=wb.active
    ws.append(['排名','姓名','总时长','总秒数'])
    for i,r in enumerate(rows,1):
        ws.append([i,r['name'],r['total']/86400,r['total']])
        ws.cell(i+1,2).data_type='s'
        ws.cell(i+1,3).number_format='[h]:mm:ss'
    for c in 'ABCD': ws.column_dimensions[c].width=22
    out=io.BytesIO()
    wb.save(out)
    return Response(out.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
@app.post('/api/{op}')
def api(op:str,d:dict,request:Request,response:Response):
    check(request.headers.get('x-lf')=='1','无效请求',403)
    t=now()
    with db() as q:
        if op not in ('state','records','manage','stats','excel'): q('begin immediate')
        if op in ('login','register'):
            n=str(d.get('name','')).strip()
            p=str(d.get('password',''))
            ip=request.client.host
            k=hashlib.sha256((ip+'|'+n.casefold()).encode()).hexdigest()
            q('delete from failures where t<=?',(t-900,))
            check(q('select count(*) from failures where k=?',(k,)).fetchone()[0]<5,'失败次数过多，请 15 分钟后再试',429)
            def fail(msg):
                q('insert into failures values(?,?)',(k,t))
                q('commit')
                raise HTTPException(400,msg)
            if op=='register':
                code=str(d.get('invite','')).strip()
                invitation=q('select id from invites where code=? and closed is null',(invite_key(code),)).fetchone()
                if not invitation:
                    fail('邀请码无效、已使用或已撤销，请向已注册用户获取新码')
                check(1<=len(n)<=20 and all(c.isalnum() or c in '_-·' for c in n),'姓名限 1 至 20 个中英文、数字或 _-·')
                check(not q('select id from users where name=?',(n,)).fetchone(),'姓名已注册')
                q('insert into users(name,s,p) values(?,?,?)',(n,*password(p)))
            u=q('select * from users where name=?',(n,)).fetchone()
            if not (u and not u['disabled'] and len(p)<=128 and hmac.compare_digest(u['p'],digest(p,u['s']))):
                fail('姓名或密码错误，或账号已停用')
            if op=='register':
                iid=invitation['id']
                check(q('update invites set code=null,used_by=?,closed=? where id=? and closed is null',(u['id'],t,iid)).rowcount==1,'邀请码已失效')
                q('insert into audit values(?,?,?)',(t,n,f'使用邀请码 #{iid} 注册'))
            q('delete from failures where k=?',(k,))
            token=secrets.token_hex(32)
            q('delete from sessions where expires<=?',(t,))
            q('insert into sessions values(?,?,?)',(token,u['id'],t+604800))
            response.set_cookie('lf',token,secure=True,httponly=True,samesite='strict',max_age=604800)
            return True
        u=user(q,request)
        uid=u['id']
        def audit(msg): q('insert into audit values(?,?,?)',(t,u['name'],msg))
        if op=='logout':
            q('delete from sessions where token=?',(request.cookies['lf'],))
            response.delete_cookie('lf')
        elif op=='password':
            check(hmac.compare_digest(u['p'],digest(str(d.get('old','')),u['s'])),'原密码错误')
            q('update users set s=?,p=? where id=?',(*password(d.get('password')),uid))
            q('delete from sessions where uid=? and token!=?',(uid,request.cookies['lf']))
            audit('修改密码')
        elif op=='avatar':
            try:
                raw=base64.b64decode(d['data'],validate=True)
                if len(raw)>2000000: raise ValueError()
                im=Image.open(io.BytesIO(raw),formats=('JPEG','PNG','WEBP'))
                if im.width*im.height>6000000 or im.width>6000 or im.height>6000: raise ValueError()
                out=io.BytesIO()
                ImageOps.fit(ImageOps.exif_transpose(im).convert('RGB'),(160,160)).save(out,'JPEG')
            except Exception: raise HTTPException(400,'仅支持 JPG、PNG、WebP，最大 2 MB、600 万像素')
            q('update users set avatar=? where id=?',(out.getvalue(),uid))
        elif op=='state':
            q('begin')
            w=q('select a from work where uid=? and b is null',(uid,)).fetchone()
            return dict(activity=activity(q,t,uid),t=t,id=uid,name=u['name'],admin=u['admin'],pic=bool(u['avatar']),start=w and w[0],
                boards={r['k']:dict(**dict(r),rows=rank(q,r['a'],r['b'],t,r['k']=='custom')) for r in q('select * from board')})
        elif op=='start':
            check(dt(t).hour>=18,'每天 18:00 后可开始计时')
            check(not q('select id from work where uid=? and b is null',(uid,)).fetchone(),'已经在计时')
            q('insert into work(uid,a) values(?,?)',(uid,t))
        elif op=='stop':
            check(q('update work set b=? where uid=? and b is null',(t,uid)).rowcount,'当前未计时')
        elif op=='admin-stop':
            check(u['admin'],'仅管理员可操作',403)
            w=q('select w.id,w.a,u.name from work w join users u on u.id=w.uid where w.id=? and w.uid=? and w.b is null',(d.get('record'),d.get('uid'))).fetchone()
            check(w and w['a']==d.get('start'),'计时已变化，请刷新后重试')
            q('update work set b=? where id=?',(t,w['id']))
            audit(f"结束 {w['name']} 的计时，{dt(w['a'])} 至 {dt(t)}")
        elif op=='records':
            target=d.get('uid',uid)
            check(target==uid or u['admin'],'无权限',403)
            return [dict(i) for i in q('select * from work where uid=? order by a desc',(target,))]
        elif op=='edit':
            w=q('select * from work where id=?',(d.get('id'),)).fetchone()
            check(w and (w['uid']==uid or u['admin']),'无权限',403)
            if w['uid']!=uid or 'original' in d:
                check(d.get('original')==[w['uid'],w['a'],w['b']],'记录已变化，请重新打开')
            a,b=d.get('a'),d.get('b')
            check(type(a)==type(b)==int and 0<a<b<=t and dt(a).hour>=18,'开始须在 18:00 后，结束须晚于开始且不超过当前时间')
            check(not q('select id from work where id<>? and uid=? and a<? and (b is null or b>?)',(w['id'],w['uid'],b,a)).fetchone(),'与其他记录重叠')
            q('update work set a=?,b=? where id=?',(a,b,w['id']))
            audit(f"记录 #{w['id']} 用户 #{w['uid']} 从 {dt(w['a'])} 至 {dt(w['b']) if w['b'] else '计时中'} 改为 {dt(a)} 至 {dt(b)}")
        elif op=='issue':
            code=secrets.token_urlsafe(15)
            iid=q('insert into invites(code,created,issuer) values(?,?,?)',(invite_key(code),t,uid)).lastrowid
            audit(f'生成邀请码 #{iid}')
            response.headers['Cache-Control']='no-store'
            return dict(id=iid,code=code)
        else:
            check(u['admin'],'仅管理员可操作',403)
            if op=='manage':
                response.headers['Cache-Control']='no-store'
                users=[dict(i) for i in q('select id,name,disabled,admin from users where name is not null')]
                names={i['id']:i['name'] for i in users}
                active={f"生成邀请码 #{r['id']}":r['id'] for r in q('select id from invites where closed is null')}
                logs=[]
                for row in q('select * from audit order by rowid desc'):
                    item=dict(row)
                    event=item['event']
                    if event in active:
                        item['revokeId']=active.pop(event)
                    elif len(logs)>=100:
                        if not active: break
                        continue
                    event=re.sub(r'^删除用户 #\d+ ', '删除用户 ',event)
                    event=re.sub(r'^记录 #\d+ 用户 #(\d+) 从 ',lambda m:'修改 '+names.get(int(m[1]),'已删除用户')+' 的计时记录，从 ',event)
                    event=re.sub(r'^切换用户 #(\d+) ',lambda m:'切换 '+names.get(int(m[1]),'已删除用户')+' 的',event)
                    item['event']=re.sub(r'邀请码 #\d+', '邀请码',event)
                    logs.append(item)
                return dict(users=users,logs=logs)
            if op=='revoke': 
                iid=d.get('id')
                check(type(iid)==int and q('update invites set closed=?,code=null where id=? and closed is null',(t,iid)).rowcount,'邀请码已失效')
                audit(f'撤销邀请码 #{iid}')
                return True
            if op=='delete-user':
                target=d.get('uid')
                check(type(target)==int and target!=uid,'不能删除自己的账号')
                victim=q('select name,admin from users where id=?',(target,)).fetchone()
                check(victim and victim['name'] and not victim['admin'],'用户不存在或为管理员')
                check(d.get('confirm')==victim['name'],'确认姓名不匹配')
                check(not q('select 1 from work where uid=? and b is null',(target,)).fetchone(),'该用户正在计时，请先结束或修正记录')
                q('delete from sessions where uid=?',(target,))
                q('update invites set code=null,closed=? where issuer=? and closed is null',(t,target))
                count=q('delete from work where uid=?',(target,)).rowcount
                # Reserve this ID so old invitations and admin actions cannot affect a new account.
                q('update users set name=null,s=null,p=null,avatar=null,disabled=1 where id=?',(target,))
                audit(f"删除用户 #{target} {victim['name']}，清除 {count} 条计时记录")
                return True
            if op=='toggle':
                target=d.get('uid')
                check(not q('select id from work where uid=? and b is null',(target,)).fetchone(),'请先修正正在计时的记录')
                check(q('update users set disabled=1-disabled where id=? and admin=0 and name is not null',(target,)).rowcount,'无法操作')
                q('delete from sessions where uid=?',(target,))
                audit(f'切换用户 #{target} 启用状态')
            elif op=='remove':
                q("delete from board where k='custom'")
                audit('撤下自定义榜')
            else:
                a,b=d.get('a'),d.get('b')
                check(type(a)==type(b)==int and 0<a<b<4102444800 and a<=t,'请选择有效时间范围')
                rows=rank(q,a,b,t,True)
                if op=='stats': return rows
                if op=='excel': return excel(rows)
                check(op=='post' and rows,'没有可发布的记录')
                q("insert or replace into board values('custom',?,?,?)",(a,b,t))
                audit(f'张贴 {dt(a)} 至 {dt(b)} 排行榜')
        return True
