const {ref,computed,watch}=Vue
const pad=x=>String(x).padStart(2,'0')
const duration=n=>[Math.floor(n/3600),Math.floor(n/60)%60,n%60].map(pad).join(':')
const field=n=>new Date((n+28800)*1000).toISOString().slice(0,19)
const date=n=>field(n).replace('T',' ')
const unix=x=>Date.parse(x+'+08:00')/1000
const app=Vue.createApp({setup(){
const s=ref(null),t=ref(0),ready=ref(false),invite=ref(''),reg=ref(false),name=ref(''),password=ref(''),old=ref(''),modal=ref(''),msg=ref(''),target=ref({}),edit=ref({}),list=ref([]),management=ref({}),result=ref(null),from=ref(''),to=ref(''),version=ref(0)
let offset=0,timeout,seq=0
function tip(x){msg.value=x;clearTimeout(timeout);timeout=setTimeout(()=>msg.value='',3500)}
async function api(op,d={}){
 const r=await fetch('/api/'+op,{method:'POST',headers:{'Content-Type':'application/json','X-LF':'1'},body:JSON.stringify(d)})
 if(r.status===401){s.value=null;modal.value='';result.value=null;ready.value=true;return}
 if(!r.ok){tip(r.status===429?'请求频繁，请稍后重试':(await r.json().catch(()=>({}))).detail||'操作失败');return}
 return op==='excel'?r.blob():r.json()
}
async function refresh(){
 const id=++seq,v=await api('state')
 if(!v||id!==seq)return
 s.value=v;ready.value=true;offset=v.t*1000-Date.now();t.value=v.t
 if(!from.value){from.value=field(v.boards.month.a).slice(0,16);to.value=field(v.boards.month.b).slice(0,16)}
}
async function login(){if(await api(reg.value?'register':'login',{name:name.value,password:password.value,invite:reg.value?invite.value:''})){password.value=invite.value='';await refresh()}}
async function logout(){await api('logout');location.reload()}
async function act(op,d){if(await api(op,d)){await refresh();return true}}
async function records(u=s.value,focus=false,board=null){const v=await api('records',{uid:u.id});if(v){list.value=v;target.value=u;edit.value={};if(focus&&v.length)beginEdit(v[0]);else if(board){
 const b=s.value.boards[board]
 const matches=v.filter(r=>board==='custom'?r.a<b.b&&(r.b??t.value)>b.a:r.a>=b.a&&r.a<b.b)
 if(matches.length===1)beginEdit(matches[0])
 if(matches.length)list.value=[...matches,...v.filter(r=>!matches.includes(r))]
}modal.value=u.id===s.value.id?'我的记录':u.name+' 的记录'}}
function beginEdit(r){
 edit.value={id:r.id,a:field(r.a),b:field(r.b??t.value),original:[r.uid,r.a,r.b]}
}
async function stopUser(u){
 const p=live.value.people.find(x=>x.id===u.id)
 if(!p||busy.value||!confirm('确认按当前时间结束 '+u.name+' 的计时？开始于 '+date(p.a)))return
 busy.value=true
 try{
  if(await act('admin-stop',{uid:u.id,record:p.record_id,start:p.a})){
   result.value=null
   if(modal.value==='统计管理')await manage()
   else if(modal.value&&modal.value!=='本月时长排行榜')await records(u)
   tip('已结束 '+u.name+' 的计时')
  }else await refresh()
 }finally{busy.value=false}
}
async function save(){const e=edit.value;if(await act('edit',{original:e.original,id:e.id,a:unix(e.a),b:unix(e.b)})){result.value=null;await records(target.value);tip('已更新')}}
const busy=ref(false)
const fresh=ref(null)
watch(modal,v=>{if(v!=='邀请码已生成')fresh.value=null})
window.addEventListener('pagehide',()=>{fresh.value=null;modal.value=''})
let fromManage=false
function closeInvite(){
 modal.value=fromManage?'统计管理':''
 if(fromManage)manage()
}
async function issue(){
 const origin=modal.value
 if(busy.value)return
 busy.value=true
 try{
  const v=await api('issue')
  if(v?.code&&s.value&&modal.value===origin){fromManage=origin==='统计管理';fresh.value=v;modal.value='邀请码已生成'}
 }finally{busy.value=false}
}
async function revokeInvite(log){
 if(!confirm('确认撤销 '+log.actor+' 于 '+date(log.t)+' 生成的邀请码？'))return
 if(await api('revoke',{id:log.revokeId}))tip('已撤销')
 if(s.value?.admin)await manage()
}
async function copyInvite(code){
 try{await navigator.clipboard.writeText(code);tip('邀请码已复制')}catch{tip('请选中邀请码手动复制')}
}
async function manage(){const v=await api('manage');if(v){management.value=v;modal.value='统计管理'}}
async function deleteUser(u){
 if(busy.value||!s.value?.admin||u.admin||u.id===s.value.id)return
 const name=prompt('永久删除 '+u.name+' 的账号、头像和全部计时记录？\n排行榜将重新计算，该用户发出的未用邀请码将失效。此操作无法撤销。\n请输入用户名「'+u.name+'」确认删除。')
 if(name===null)return
 if(name!==u.name)return tip('用户名不匹配，已取消删除')
 busy.value=true
 try{
  if(await act('delete-user',{uid:u.id,confirm:name})){
   result.value=null
   list.value=[]
   await manage()
   tip('用户已删除')
  }
 }finally{busy.value=false}
}
async function toggle(u){if(confirm('确认切换 '+u.name+' 的账号状态？')&&await act('toggle',{uid:u.id}))manage()}
async function change(){if(await api('password',{old:old.value,password:password.value})){password.value=old.value='';tip('密码已修改')}}
function upload(e){const file=e.target.files[0];if(!file)return;if(file.size>2000000)return tip('头像不能超过 2 MB');const reader=new FileReader();reader.onload=async()=>{if(await act('avatar',{data:reader.result.split(',')[1]})){version.value=Date.now();tip('头像已更新')}};reader.readAsDataURL(file)}
const range=()=>({a:unix(from.value),b:unix(to.value)})
watch([from,to],()=>result.value=null)
async function stats(){const x=range(),v=await api('stats',x);if(v&&x.a===range().a&&x.b===range().b)result.value=v}
async function post(){if(result.value?.length&&await act('post',range())){tip('自定义榜已张贴');result.value=null}}
async function download(){const blob=await api('excel',range());if(blob){const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='模拟雷锋排行榜.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)}}
const keys=computed(()=>['day','month','custom'].filter(k=>s.value?.boards[k]))
function rows(k){let b=s.value.boards[k];return b.rows.map(r=>({...r,total:r.total+(r.live?Math.max(0,(k==='custom'?Math.min(t.value,b.b):t.value)-s.value.t):0)})).sort((a,b)=>b.total-a.total||a.id-b.id)}
function label(k){const b=s.value.boards[k],x=field(b.a);return k==='day'?x.slice(5,7)+'月'+x.slice(8,10)+'日':k==='month'?x.slice(5,7)+'月':date(b.a).slice(0,16)+' 至 '+date(b.b).slice(0,16)}
const titlesByHour=['🌱 初出茅庐','☕ 咖啡续命','💪 渐入佳境','🔥 舍我其谁','🌙 与月为伴','🏠 公司是我家','🫡 当代活雷锋','🫡 当代活雷锋','🚑 同志，请注意身体']
const live=computed(()=>{
 const v=s.value?.activity
 if(!v)return null
 const delta=Math.max(0,t.value-s.value.t)
 const people=v.active.map(p=>{
  const elapsed=Math.max(0,t.value-p.a)
  return {...p,elapsed,title:titlesByHour[Math.min(8,Math.floor(elapsed/3600))]}
 })
 const today=v.today+delta*people.filter(p=>p.a>=v.day).length
 const mine=v.mine+(s.value.start>=v.month?delta:0)
 const monthly=(v.monthly||[]).map(r=>({...r,total:r.total+(r.live?delta:0)})).sort((a,b)=>b.total-a.total||a.id-b.id)
 return {monthly,people,today,metrics:[
 ['正在加班',people.length+' 人','M3 21v-2a6 6 0 0 1 12 0v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M16 4q6 3 0 7m1 3q5 1 4 7'],
 ['今日累计',duration(today),'M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20M12 6v6l4 2'],
 ['本月时长最佳',monthly.length?duration(monthly[0].total):'虚位以待','M6 3h12v5a6 6 0 0 1-12 0ZM6 5H2q0 6 5 6M18 5h4q0 6-5 6M12 14v6m-5 1h10'],
 ['我的本月时长',duration(mine),'M3 8h14v6a6 6 0 0 1-6 6H9a6 6 0 0 1-6-6ZM17 9h2a3 3 0 0 1 0 6h-2M6 2v3m4-3v3m4-3v3']
 ]}
})
function poll(){refresh().catch(()=>tip('连接异常，正在重试'))}
poll();setInterval(()=>{if(s.value)t.value=Math.floor((Date.now()+offset)/1000)},1000);setInterval(()=>{if(s.value&&!document.hidden)poll()},5000);window.addEventListener('focus',poll)
return {stopUser,beginEdit,closeInvite,fresh,revokeInvite,busy,issue,copyInvite,invite,live,s,t,ready,reg,name,password,old,modal,msg,target,edit,list,management,result,from,to,version,keys,rows,label,titles:{day:'昨日雷锋排行榜',month:'上月雷锋排行榜',custom:'自定义排行榜'},duration,date,field,login,logout,act,records,save,manage,toggle,deleteUser,change,upload,stats,post,download}
}})
app.component('portrait',{props:['u'],template:'<img class="avatar" v-if="u.pic" :src="url"><span class="avatar" v-else>{{u.name[0]}}</span>',computed:{url(){return '/avatar/'+this.u.id+'?v='+this.$root.version}}})
app.config.errorHandler=e=>{console.error(e);alert('请求异常，请刷新后重试')}
app.mount('#app')
