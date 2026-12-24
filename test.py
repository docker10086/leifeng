import tempfile,os,time,subprocess,sys
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory() as tmp:
 os.environ['LF_DB']=tmp+'/test.db'
 with open(tmp+'/fake','w') as f:f.write('2026-11-30 19:00')
 os.environ['FAKE']=tmp+'/fake'
 proc=subprocess.Popen(['venv/bin/python','-c',"import app,uvicorn,os;app.now=lambda:app.stamp(app.datetime.fromisoformat(open(os.environ['FAKE']).read()));uvicorn.run(app.app,port=18092,access_log=False)"])
 try:
  for _ in range(100):
   if os.path.exists(tmp+'/initial-password'):break
   time.sleep(0.05)
  with sync_playwright() as p:
   browser=p.chromium.launch(executable_path='/usr/lib64/chromium-browser/headless_shell',args=['--no-sandbox','--disable-gpu'])
   page=browser.new_page(ignore_https_errors=True,viewport={'width':1400,'height':940})
   page.on('pageerror',lambda e:print('ERROR',e))
   page.set_default_timeout(4500)
   def click(x):page.get_by_text(x,exact=True).first.click()
   def login(n,pw):
    page.locator('input').nth(0).fill(n)
    page.locator('input').nth(1).fill(pw)
    page.locator('form .red').click()
    page.wait_for_selector('.grid')
   page.goto('http://127.0.0.1:18092')
   assert page.title()=='模拟雷锋排行榜'
   assert page.locator('.poem').inner_text()=='月亮不睡我不睡，深夜加班就是我'
   assert page.request.post('http://127.0.0.1:18092/api/issue',data={},headers={'X-LF':'1'}).status==401
   login('admin',open(tmp+'/initial-password').read())
   click('邀请码与用户管理')
   page.locator('.dialog').get_by_text('生成邀请码',exact=True).click()
   code=page.locator('.dialog code').first.inner_text()
   click('关闭并返回')
   page.wait_for_selector('.dialog h3')
   assert code not in page.inner_text('body')
   page.reload()
   click('邀请码与用户管理')
   page.wait_for_selector('.dialog h3')
   assert code not in page.inner_text('body') and not page.locator('.dialog code').count()
   page.locator('.dialog').get_by_text('生成邀请码',exact=True).click()
   spare=page.locator('.dialog code').first.inner_text()
   assert code!=spare
   page.context.clear_cookies()
   page.reload()
   click('还没有账号？立即注册')
   page.locator('input').nth(2).fill(code)
   login('测试员','12345678')
   page.wait_for_selector('.rest')
   assert '虚位以待' in page.inner_text('.metrics')
   assert not page.locator('.toolbar').count()
   def api(op,d={}):
    r=page.request.post('http://127.0.0.1:18092/api/'+op,data=d,headers={'X-LF':'1','Cookie':'lf='+next(x['value'] for x in page.context.cookies() if x['name']=='lf')})
    print(op,r.status,'');return r.status,r.json() if op!='excel' else len(r.body())
   assert api('manage')[0]==403
   assert api('delete-user',dict(uid=1,confirm='admin'))[0]==403
   assert api('revoke',{'id':2})[0]==403
   click('生成邀请码')
   membercode=page.locator('.dialog code').inner_text()
   assert membercode and membercode not in (code,spare)
   click('关闭并返回')
   assert not page.locator('.dialog').count()
   other=browser.new_page()
   other.goto('http://127.0.0.1:18092')
   other.get_by_text('还没有账号？立即注册').click()
   for field,value in zip(other.locator('input').all(),['受邀人','12345678',membercode]):field.fill(value)
   other.locator('form .red').click()
   other.wait_for_selector('.grid',timeout=5000)
   other.close()
   assert api('register',dict(name='再次使用',password='12345678',invite=membercode))[0]==400
   print('member invite PASS')
   assert api('register',dict(name='重复',password='12345678',invite=code))[0]==400
   assert api('register',dict(name='重复',password='12345678'))[0]==400
   assert api('register',dict(name='admin',password='12345678',invite=spare))[0]==400
   import concurrent.futures,urllib.request,urllib.error,json
   def register(i):
    req=urllib.request.Request('http://127.0.0.1:18092/api/register',json.dumps(dict(name='race'+str(i),password='12345678',invite=spare)).encode(),{'Content-Type':'application/json','X-LF':'1'})
    try:return urllib.request.urlopen(req).status
    except urllib.error.HTTPError as e:return e.code
   with concurrent.futures.ThreadPoolExecutor(2) as pool:
    outcomes=sorted(pool.map(register,[1,2]))
    print('race',outcomes)
    assert outcomes==[200,400]
   assert api('register',dict(name='fake',password='12345678',invite='bad'))[0]==400
   for i in range(5): assert api('login',dict(name='baduser',password='wrong'))[0]==400
   assert api('login',dict(name='baduser',password='wrong'))[0]==429
   assert api('avatar',dict(data='bad'))[0]==400
   click('▶　开始计时')
   page.wait_for_selector('text=结束计时')
   assert api('start')[0]==400
   def jump(x):
    with open(tmp+'/next','w') as f:f.write(x)
    os.replace(tmp+'/next',tmp+'/fake')
    time.sleep(1.2)
   jump('2026-11-30 21:10')
   page.reload()
   page.wait_for_selector('.crew')
   assert '渐入佳境' in page.inner_text('.crew')
   assert page.inner_text('.metrics').count('02:10:0')==3
   assert '测试员' in page.inner_text('.best')
   assert not page.locator('.timer-tools').count()
   assert api('admin-stop',dict(uid=2,record=1,start=0))[0]==403
   page.locator('.month-link').click()
   assert '测试员' in page.inner_text('.monthly-row')
   click('×')
   jump('2026-12-01 02:59')
   assert not api('state')[1]['boards']['day']['rows']
   jump('2026-12-01 03:00')
   s=api('state')[1]
   assert s['activity']['today']==s['activity']['mine']==0 and len(s['activity']['active'])==1
   page.reload()
   page.wait_for_selector('.crew')
   for width in [1400,390]:
    page.set_viewport_size({'width':width,'height':940})
    for board in ['.day','.month']:
     crown=page.locator(board+' .crown')
     assert crown.count()==1 and crown.is_visible()
     assert crown.evaluate('e=>{const b=e.getBoundingClientRect(),m=e.parentElement.getBoundingClientRect(),h=e.closest("section").querySelector(".heading span").getBoundingClientRect();return b.top>=h.bottom && b.bottom<m.top+m.height/3 && Math.abs(b.left+b.width/2-m.left-m.width/2)<1}')
   print('crown PASS')
   assert '请注意身体' in page.inner_text('.crew')
   for k in ['day','month']:
    row=s['boards'][k]['rows'][0]
    assert row['live'] and row['total']==28800
   assert not s['activity']['monthly']
   adminpage=browser.new_page()
   adminpage.goto('http://127.0.0.1:18092')
   adminpage.locator('input').first.fill('admin')
   adminpage.locator('input').nth(1).fill(open(tmp+'/initial-password').read())
   adminpage.locator('.login .red').click()
   adminpage.locator('.day .timer-tools').get_by_text('修改时间').click()
   adminpage.wait_for_selector('.dialog form')
   adminpage.get_by_text('×',exact=True).click()
   adminpage.once('dialog',lambda d:d.accept())
   adminpage.locator('.crew').get_by_text('结束计时').click()
   adminpage.wait_for_selector('.rest')
   assert api('state')[1]['start'] is None
   adminpage.locator('.day .timer-tools').get_by_text('修改时间').click()
   adminpage.locator('.dialog form input').nth(1).fill('2026-12-01T02:50')
   adminpage.get_by_text('保存修改').click()
   adminpage.wait_for_selector('.dialog form',state='detached')
   assert api('state')[1]['boards']['day']['rows'][0]['total']==28200
   adminpage.close()
   print('admin controls PASS')
   assert api('start')[0]==400
   assert api('edit',dict(id=1,a=s['start'],b=s['t']-900))[0]==200
   assert api('state')[1]['boards']['day']['rows'][0]['total']==27900
   assert api('login',dict(name='admin',password=open(tmp+'/initial-password').read()))[0]==200
   v=api('issue')[1]
   admin=api('manage')[1]
   assert 'invites' not in admin and v['code'] not in str(admin)
   page.reload()
   assert any(l.get('revokeId')==v['id'] for l in admin['logs'])
   click('邀请码与用户管理')
   page.once('dialog',lambda d:d.accept())
   page.get_by_text('撤销',exact=True).first.click()
   page.get_by_text('撤销',exact=True).first.wait_for(state='detached')
   click('×')
   assert api('register',dict(name='revoked',password='12345678',invite=v['code']))[0]==400
   span=dict(a=s['start']+60,b=s['start']+3600)
   assert api('stats',span)[1][0]['total']==3540
   assert api('post',span)[0]==200
   assert api('excel',span)[1]>3000
   page.reload()
   page.wait_for_selector('.custom')
   page.screenshot(path=tmp+"/test.png")
   page.set_viewport_size({'width':390,'height':844})
   assert page.evaluate('document.documentElement.scrollWidth')==390
   assert api('delete-user',dict(uid=1,confirm='admin'))[0]==400
   assert api('delete-user',dict(uid=2,confirm='wrong'))[0]==400
   page.set_viewport_size({'width':1200,'height':900})
   click('邀请码与用户管理')
   row=page.locator('.dialog .line').filter(has_text='测试员')
   assert not page.locator('.dialog .line').filter(has_text='admin').get_by_text('删除用户').count()
   page.once('dialog',lambda d:d.dismiss())
   row.get_by_text('删除用户').click()
   assert row.count()==1
   page.once('dialog',lambda d:d.accept('测试员'))
   row.get_by_text('删除用户').click()
   row.wait_for(state='detached')
   assert '#' not in page.locator('.dialog').inner_text()
   assert '删除用户 测试员' in page.locator('.dialog').inner_text()
   assert not api('state')[1]['boards']['day']['rows']
   assert api('login',dict(name='测试员',password='12345678'))[0]==400
   print('PASS')
 finally:
  proc.terminate()
  proc.wait()
