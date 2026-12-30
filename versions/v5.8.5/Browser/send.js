importScripts('domains.js')
const BASE='http://127.0.0.1:49371/'
const MAX_AGE=15*60*1000
const ERRORS=new Set([
 'Open Kestrel and retry pending handoffs before resuming browser downloads.',
 'Accepted by Kestrel. Check the browser copy and retry cancellation.'
])
const note=(message)=>chrome.notifications.create({type:'basic',title:'Kestrel',message,iconUrl:'mark.png'})
const prefs=()=>chrome.storage.local.get({mode:'ask',min:0,sites:''})
const post=(path,data)=>fetch(BASE+path,{method:'POST',body:JSON.stringify(data),signal:AbortSignal.timeout(4500)})
const outcome=async(message)=>{await chrome.storage.local.set({outcome:message});await badge()}
async function badge(){
 try{
  const p=await prefs(),all=await chrome.storage.local.get(null)
  const stuck=Object.keys(all).some(k=>k.startsWith('handoff:'))
  await chrome.action.setBadgeText({text:p.mode==='off'?'':(stuck||ERRORS.has(all.outcome)?'!':p.mode==='ask'?'?':'ON')})
 }catch{}
}
async function notifyOnce(key,message){
 try{
  const stamp=(await chrome.storage.local.get(key))[key]||0
  if(Date.now()-stamp>10*60*1000){await chrome.storage.local.set({[key]:Date.now()});await note(message)}
 }catch{}
}
async function review(url,auto=false,filename=""){
 const r=await fetch(BASE+(auto?'capture':'review'),{method:'POST',body:filename?JSON.stringify({url,filename}):url,signal:AbortSignal.timeout(4000)})
 if(!r.ok)throw Error()
 return r.status
}
async function hasDownloadsPermission(){
 try{return await chrome.permissions.contains({permissions:['downloads']})}catch{return false}
}
async function requestDownloadsPermission(){
 if(await hasDownloadsPermission())return true
 try{return !!await chrome.permissions.request({permissions:['downloads']})}catch{return false}
}
function eligible(d,p){
 if(!d||p.mode==='off'||d.incognito||d.byExtensionId||d.paused||d.state!=='in_progress'||(d.danger&&d.danger!=='safe'))return false
 if(p.min>0&&!(d.totalBytes>=p.min*1048576))return false
 const sites=excludedSites(p.sites)
 try{return [d.url,d.finalUrl||d.url,d.referrer||d.url].every(raw=>{
  const u=new URL(raw)
  return /^https?:$/.test(u.protocol)&&!u.username&&!u.password&&!excludedHost(u.hostname,sites)
 })}catch{return false}
}
async function connect(){
 const status=async()=>{
  const r=await post('status',1)
  if(!r.ok)throw Error()
  return (await r.json()).ownership===2
 }
 try{return await status()}catch{
  try{await chrome.runtime.sendNativeMessage('com.kestrel.launcher',{command:'launch'})}catch{}
  for(let i=0;i<12;i++){
   await new Promise(r=>setTimeout(r,700))
   try{return await status()}catch{}
  }
  throw Error()
 }
}
const busy=new Set()
const getDownload=async id=>(await chrome.downloads.search({id}))[0]
const expired=job=>!job||!job.started||Date.now()-Date.parse(job.started)>MAX_AGE
async function resumeDownload(n){
 try{const d=await getDownload(n);if(d?.paused)await chrome.downloads.resume(n)}catch{}
}
async function expire(key,job,n,message){
 await chrome.storage.local.remove(key)
 await resumeDownload(n)
 await outcome(message)
 await note(message)
}
async function processDownload(n,approved=false){
 if(busy.has(n))return
 if(!(await hasDownloadsPermission())){
  await outcome('Download permission is required for Kestrel capture. Keep the download in your browser.')
  await notifyOnce('permNotice','Allow the Downloads permission in the Kestrel toolbar popup to capture downloads.')
  return
 }
 busy.add(n)
 const key='handoff:'+n
 let job
 const save=async phase=>{job.phase=phase;await chrome.storage.local.set({[key]:job})}
 const finish=async message=>{await outcome(message);await chrome.storage.local.remove(key)}
 try{
  job=(await chrome.storage.local.get(key))[key]
  if(job&&expired(job))return await expire(key,job,n,'Stuck handoff cleared. Browser download resumed.')
  let d=await getDownload(n)
  if(!job){
   const p=await prefs()
   if(!eligible(d,p))return
   if((await chrome.storage.local.get('bypass')).bypass){
    await chrome.storage.local.remove('bypass')
    return outcome('Kept in browser')
   }
   if(p.mode==='ask'&&!approved){
    return chrome.notifications.create('review-'+n,{type:'basic',title:'Download with Kestrel?',iconUrl:'mark.png',message:new URL(d.url).hostname,buttons:[{title:'Send to Kestrel'},{title:'Keep in browser'}]})
   }
   job={id:crypto.randomUUID().replaceAll('-',''),started:d.startTime}
   await save('starting')
  }
  if(!d||d.startTime!==job.started||(d.state!=='in_progress'&&job.phase!=='owned')){
   return finish('Browser transfer ended. Check Kestrel before retrying.')
  }
  if(job.phase==='starting'){
   if(!d.paused)await chrome.downloads.pause(n)
   await save('paused')
  }
  if(job.phase==='paused'){
   let connected=false,protocolOk=true
   try{const r=await post('status',1);if(r.ok){const info=await r.json();connected=info.ownership===2;protocolOk=info.protocol===1} else {connected=await connect()}}catch{try{connected=await connect()}catch{}}
   if(!connected){
    await save('resume')
   }else if(!protocolOk){
    await save('resume')
    await resumeDownload(n)
    return finish('Kestrel update required. Browser download kept.')
   }else{
    d=await getDownload(n)
    for(let i=0;i<8&&d&&!d.filename;i++){
     await new Promise(r=>setTimeout(r,150))
     d=await getDownload(n)
    }
    if(!d?.paused||!eligible({...d,paused:false},await prefs()))await save('resume')
    else await save('claiming')
   }
  }
  if(job.phase==='claiming'){
   for(let i=0;i<18;i++){
    let r=await post('ownership',{id:job.id})
    if(r.status===404){
     if(!d.paused)return finish('Browser resumed. Check for an existing Kestrel job.')
     r=await post('claim',{id:job.id,url:d.finalUrl||d.url,filename:(d.filename||'').split(/[\\/]/).pop()})
    }
    if(r.status===201&&/^[a-f0-9]{32}$/.test(await r.text())){await save('owned');break}
    if(r.status===204){await save('resume');break}
    if(r.status!==202)throw Error()
    await new Promise(r=>setTimeout(r,1000))
   }
   if(job.phase==='claiming')return outcome('Waiting for your decision in the Kestrel download window.')
  }
  if(job.phase==='resume'){
   await resumeDownload(n)
   return finish('Kept in browser. Open or update Kestrel if capture was expected.')
  }
  if(job.phase==='owned'){
   const ownership=await post('ownership',{id:job.id})
   if(ownership.status===204){
    await save('resume')
    await resumeDownload(n)
    return finish('Removed from Kestrel. Kept in browser.')
   }
   if(ownership.status!==201||!/^[a-f0-9]{32}$/.test(await ownership.text()))throw Error()
   const before=await getDownload(n)
   if(before?.state==='in_progress')await chrome.downloads.cancel(n)
   const after=await getDownload(n)
   if(after&&after.state!=='interrupted')throw Error()
   return finish('Accepted by Kestrel. Browser copy cancelled.')
  }
 }catch{
  const message=job?.phase==='owned'?'Accepted by Kestrel. Check the browser copy and retry cancellation.':'Open Kestrel and retry pending handoffs before resuming browser downloads.'
  await outcome(message)
  if(job&&expired(job))await expire(key,job,n,'Stuck handoff cleared. Browser download resumed.')
  else if(job&&!job.warned){job.warned=true;await save(job.phase);await note(message)}
 }finally{busy.delete(n);await badge()}
}
async function reset(){
 const all=await chrome.storage.local.get(null)
 for(const key of Object.keys(all).filter(k=>k.startsWith('handoff:'))){
  await chrome.storage.local.remove(key)
  await resumeDownload(Number(key.slice(8)))
 }
 await outcome('Pending handoffs reset. Browser downloads resumed.')
}
async function recover(){
 const all=await chrome.storage.local.get(null)
 await Promise.all(Object.keys(all).filter(k=>k.startsWith('handoff:')).map(k=>processDownload(Number(k.slice(8)))))
 const after=await chrome.storage.local.get(null)
 if(!Object.keys(after).some(k=>k.startsWith('handoff:'))&&ERRORS.has(after.outcome))await outcome('')
}
let creation=Promise.resolve()
function created(d){
 creation=creation.then(async()=>{
  const p=await prefs()
  if(p.min>0&&d.totalBytes<0)await new Promise(r=>setTimeout(r,700))
  const bypass=(await chrome.storage.local.get('bypass')).bypass
  if(bypass&&eligible(await getDownload(d.id),p)){
   await chrome.storage.local.remove('bypass');await outcome('Kept in browser');return
  }
  processDownload(d.id)
 }).catch(()=>{})
}
function listen(){
 if(chrome.downloads&&!chrome.downloads.onCreated.hasListener(created))chrome.downloads.onCreated.addListener(created)
}
listen()
chrome.permissions.onAdded.addListener(listen)
chrome.notifications.onButtonClicked.addListener((id,choice)=>{
 chrome.notifications.clear(id)
 if(choice===0&&id.startsWith('review-'))processDownload(Number(id.slice(7)),true)
})
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
 if(msg.retry&&sender.id===chrome.runtime.id){recover().then(()=>reply(true));return true}
 if(msg.reset&&sender.id===chrome.runtime.id){reset().then(()=>reply(true));return true}
 if(msg.action==='direct'&&typeof msg.url==='string'){
  review(msg.url).then(()=>reply(true)).catch(()=>reply(false))
  return true
 }
})
chrome.alarms.onAlarm.addListener(a=>{if(a.name==='recover')recover()})
chrome.runtime.onStartup.addListener(()=>{listen();badge();recover()})
chrome.runtime.onInstalled.addListener(async()=>{
 chrome.contextMenus.removeAll(()=>chrome.contextMenus.create({id:'kestrel',title:'Send link to Kestrel',contexts:['link'],targetUrlPatterns:['http://*/*','https://*/*']}))
 const stored=await chrome.storage.local.get('mode')
 if(stored.mode===undefined)await chrome.storage.local.set({mode:'ask'})
 listen();await badge();await recover()
 if(!(await requestDownloadsPermission()))await notifyOnce('permNotice','Allow the Downloads permission in the Kestrel toolbar popup to capture downloads.')
})
chrome.alarms.get('recover').then(a=>{if(!a)chrome.alarms.create('recover',{periodInMinutes:1})})
