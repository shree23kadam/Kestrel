const note=(message)=>chrome.notifications.create({type:'basic',title:'Kestrel',message,iconUrl:'mark.png'})
async function review(url,auto=false,filename=""){
 const r=await fetch('http://127.0.0.1:49371/'+(auto?'capture':'review'),{method:'POST',body:filename?JSON.stringify({url,filename}):url,signal:AbortSignal.timeout(4000)})
 if(!r.ok)throw Error()
 return r.status
}
chrome.runtime.onInstalled.addListener(()=>chrome.contextMenus.create({id:'kestrel',title:'Send link to Kestrel',contexts:['link'],targetUrlPatterns:['http://*/*','https://*/*']}))
chrome.contextMenus.onClicked.addListener(info=>{if(info.menuItemId==='kestrel')review(info.linkUrl).catch(()=>note('Open Kestrel 4.0.17 and send the link again.'))})

function eligible(d,p){
 if(!d||p.mode==='off'||d.incognito||d.byExtensionId||d.paused||d.state!=='in_progress'||(d.danger&&d.danger!=='safe'))return false
 if(p.min>0&&!(d.totalBytes>=p.min*1048576))return false
 const sites=p.sites.toLowerCase().split(/[,\s]+/).filter(Boolean)
 try{return [d.url,d.finalUrl||d.url,d.referrer||d.url].every(raw=>{
 const u=new URL(raw)
 return /^https?:$/.test(u.protocol)&&!u.username&&!u.password&&!sites.some(x=>u.hostname===x||u.hostname.endsWith('.'+x))
 })}catch{return false}
}
const prefs=()=>chrome.storage.local.get({mode:'off',min:0,sites:''})
async function capture(n){
 let paused=false
 try{
 const [d]=await chrome.downloads.search({id:n})
 if(!eligible(d,await prefs()))return
 await chrome.downloads.pause(n);paused=true
 await review(d.finalUrl||d.url,true,(d.filename||'').split(/[\\/]/).pop())
 }catch{
 if(paused)await chrome.downloads.resume(n).catch(()=>{})
 return note('Kestrel unavailable. Check Brave downloads.')
 }
 try{
 await chrome.downloads.cancel(n)
 await chrome.downloads.erase({id:n})
 }catch{note('Kestrel accepted the link. Check Brave for a remaining copy.')}
}
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
 if(msg?.action!=='direct'||sender.id!==chrome.runtime.id||!sender.tab)return
 ;(async()=>{
 const p=await prefs()
 if(p.mode!=='review'||!eligible({url:msg.url,referrer:sender.url,state:'in_progress',incognito:sender.tab.incognito},p))return false
 await review(msg.url,true)
 return true
 })().then(reply,()=>{note('Open Kestrel and click the link again.');reply(true)})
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

