const note=(message)=>chrome.notifications.create({type:'basic',title:'Kestrel',message,iconUrl:'mark.png'})
async function review(url){
 const r=await fetch('http://127.0.0.1:49370/review',{method:'POST',body:url,signal:AbortSignal.timeout(4000)})
 if(!r.ok)throw Error()
}
chrome.runtime.onInstalled.addListener(()=>chrome.contextMenus.create({id:'kestrel',title:'Send link to Kestrel',contexts:['link'],targetUrlPatterns:['http://*/*','https://*/*']}))
chrome.contextMenus.onClicked.addListener(info=>{if(info.menuItemId==='kestrel')review(info.linkUrl).catch(()=>note('Open Kestrel 3.1.0 and send the link again.'))})
chrome.action.onClicked.addListener(async()=>{
 let on=!(await chrome.storage.local.get('auto')).auto
 if(on&&!await chrome.permissions.request({permissions:['downloads']}))return
 await chrome.storage.local.set({auto:on})
 await chrome.action.setBadgeText({text:on?'ON':''})
 if(!on)await chrome.permissions.remove({permissions:['downloads']})
 chrome.runtime.reload()
})
chrome.downloads?.onCreated.addListener(async d=>{
 if(d.incognito||d.byExtensionId||d.state!=='in_progress'||!/^https?:\/\//i.test(d.url)||!(await chrome.storage.local.get('auto')).auto)return
 try{
 await chrome.notifications.create('review-'+d.id,{type:'basic',title:'Kestrel • new download',iconUrl:'mark.png',message:'Keep downloading in your browser for signed-in sites, or pause and review the URL in Kestrel.',buttons:[{title:'Pause and review'},{title:'Keep in browser'}]})
 }catch{}
})
chrome.notifications.onButtonClicked.addListener(async(id,choice)=>{
 if(!id.startsWith('review-'))return
 chrome.notifications.clear(id)
 if(choice!==0)return
 const n=Number(id.slice(7))
 let paused=false
 try{
 const [d]=await chrome.downloads.search({id:n})
 if(!d||d.paused||d.state!=='in_progress')return
 await chrome.downloads.pause(n);paused=true
 await review(d.finalUrl||d.url)
 await note('Original paused. Resume it in browser Downloads if login is required. Cancel it after Kestrel succeeds.')
 }catch{if(paused)await chrome.downloads.resume(n).catch(()=>{});note('Handoff unavailable. Check browser Downloads.')}
})
