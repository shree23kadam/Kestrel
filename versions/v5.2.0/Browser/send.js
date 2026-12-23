importScripts('domains.js')
async function accepted(url,filename){
 const post=(path,body)=>fetch('http://127.0.0.1:49371/'+path,{method:'POST',body,signal:AbortSignal.timeout(4000)})
 let r=await post('pending',filename?JSON.stringify({url,filename}):url)
 if(r.status===202){
  const token=await r.text(),until=Date.now()+600000
  while(r.status===202&&Date.now()<until){
   await new Promise(resolve=>setTimeout(resolve,750))
   r=await post('decision',token)
  }
 }
 if(r.status===204)return false
 if(r.status!==201)throw Error()
 return true
}
const note=(message)=>chrome.notifications.create({type:'basic',title:'Kestrel',message,iconUrl:'mark.png'})
async function review(url,auto=false,filename=""){
 const r=await fetch('http://127.0.0.1:49371/'+(auto?'capture':'review'),{method:'POST',body:filename?JSON.stringify({url,filename}):url,signal:AbortSignal.timeout(4000)})
 if(!r.ok)throw Error()
 return r.status
}
chrome.runtime.onInstalled.addListener(()=>chrome.contextMenus.removeAll(()=>chrome.contextMenus.create({id:'kestrel',title:'Send link to Kestrel',contexts:['link'],targetUrlPatterns:['http://*/*','https://*/*']})))
chrome.contextMenus.onClicked.addListener(info=>{if(info.menuItemId==='kestrel')review(info.linkUrl).catch(()=>note('Open Kestrel and send the link again.'))})

function eligible(d,p){
 if(!d||p.mode==='off'||d.incognito||d.byExtensionId||d.paused||d.state!=='in_progress'||(d.danger&&d.danger!=='safe'))return false
 if(p.min>0&&!(d.totalBytes>=p.min*1048576))return false
 const sites=excludedSites(p.sites)
 try{return [d.url,d.finalUrl||d.url,d.referrer||d.url].every(raw=>{
 const u=new URL(raw)
 return /^https?:$/.test(u.protocol)&&!u.username&&!u.password&&!excludedHost(u.hostname,sites)
 })}catch{return false}
}
const prefs=()=>chrome.storage.local.get({mode:'off',min:0,sites:''})
async function capture(n){
 let paused=false
 try{
 const [d]=await chrome.downloads.search({id:n})
 if(!eligible(d,await prefs()))return
 await chrome.downloads.pause(n);paused=true
 if(!await accepted(d.finalUrl||d.url,(d.filename||'').split(/[\\/]/).pop()))return await chrome.downloads.resume(n)
 }catch{
 if(paused)await chrome.downloads.resume(n).catch(()=>{})
 return note('Kestrel unavailable. Check your browser downloads.')
 }
 try{
 await chrome.downloads.cancel(n)
 await chrome.downloads.erase({id:n})
 }catch{note('Kestrel accepted the link. Check your browser for a remaining copy.')}
}
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
 if(msg?.action!=='direct'||sender.id!==chrome.runtime.id||!sender.tab)return
 ;(async()=>{
 const p=await prefs()
 if(p.mode!=='review'||!eligible({url:msg.url,referrer:sender.url,state:'in_progress',incognito:sender.tab.incognito},p))return false
 await review(msg.url,true)
 return true
 })().then(reply,()=>{note('Kestrel unavailable. Returning link to your browser.');reply(false)})
 return true
})
async function created(d){
 const p=await prefs()
 if(!eligible(d,p))return
 if(p.mode==='review')return capture(d.id)
 await chrome.notifications.create('review-'+d.id,{type:'basic',title:'Download with Kestrel?',iconUrl:'mark.png',message:new URL(d.url).hostname,buttons:[{title:'Pause and review'},{title:'Keep in browser'}]})
}
function listen(){
 if(chrome.downloads&&!chrome.downloads.onCreated.hasListener(created))chrome.downloads.onCreated.addListener(created)
}
listen()
chrome.permissions.onAdded.addListener(listen)
chrome.notifications.onButtonClicked.addListener(async(id,choice)=>{
 chrome.notifications.clear(id)
 if(choice!==0)return
 if(id.startsWith('review-'))await capture(Number(id.slice(7)))
})

