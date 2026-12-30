const el=id=>document.getElementById(id)
async function connectionStatus(){
 const status=el('connection')
 try{
  const r=await fetch('http://127.0.0.1:49371/status',{method:'POST',body:'1',signal:AbortSignal.timeout(2500)})
  if(!r.ok){status.textContent='Connection status unavailable';return false}
  const info=await r.json()
  if(info.protocol!==1||typeof info.appVersion!=='string')throw Error()
  status.textContent='Connected to Kestrel '+info.appVersion
  const upd=document.getElementById('update')
  if(upd){
    if(info.updateAvailable&&info.latestVersion){
      upd.textContent='Update available: Kestrel '+info.latestVersion
      upd.hidden=false
      const btn=document.getElementById('updateBtn')
      if(btn){btn.hidden=false;btn.onclick=async()=>{try{const r=await fetch('http://127.0.0.1:49371/update',{method:'POST',body:'1',signal:AbortSignal.timeout(2500)});if(r.ok)return}catch{}try{await chrome.runtime.sendNativeMessage('com.kestrel.launcher',{command:'launch'})}catch{};chrome.tabs.create({url:'https://github.com/shree23kadam/Kestrel/releases/latest'})}}
    }else{upd.hidden=true;const btn=document.getElementById('updateBtn');if(btn)btn.hidden=true}
  }
  return true
 }catch{status.textContent='Open Kestrel to connect';return false}
}
async function statusLine(){
 const perm=document.getElementById('permission')
 const all=await chrome.storage.local.get(null)
 const pending=Object.keys(all).filter(k=>k.startsWith('handoff:')).length
 const has=await chrome.permissions.contains({permissions:['downloads']}).catch(()=>false)
 perm.textContent=(has?'Downloads permission: allowed':'Downloads permission: not granted · click Save to allow')
   +(pending?' · '+pending+' pending handoff'+(pending>1?'s':''):'')
 el('recover').textContent=pending?'Fix stuck handoffs ('+pending+')':'Fix stuck handoffs'
 el('outcome').textContent=all.bypass?'Next download stays in browser':(all.outcome||'')
 el('outcome').className=all.outcome&&!all.bypass?'error':''
 const mode=all.mode??'ask'
 try{await chrome.action.setBadgeText({text:pending?'!':mode==='off'?'':mode==='ask'?'?':'ON'})}catch{}
}
let prefs
chrome.storage.local.get({mode:'ask',min:0,sites:''}).then(async p=>{
 prefs=p
 for(const k in p)el(k).value=p[k]
 // One-time automatic permission prompt on popup open; no extra Save click needed.
 if(p.mode!=='off'&&!await chrome.permissions.contains({permissions:['downloads']}).catch(()=>false)){
  try{await chrome.permissions.request({permissions:['downloads']})}catch{}
 }
 await Promise.all([connectionStatus(),statusLine()])
 if(p.mode!=='off')chrome.runtime.sendMessage({retry:true}).catch(()=>{})
})
document.querySelector('form').onsubmit=async e=>{
 e.preventDefault()
 const mode=el('mode').value, perm={permissions:['downloads']}
 try{
  if(mode!=='off'&&!await chrome.permissions.request(perm))throw Error('Download permission is needed for capture.')
  await chrome.storage.local.set({mode,min:Number(el('min').value),sites:excludedSites(el('sites').value).join(', '),outcome:''})
  await chrome.action.setBadgeText({text:mode==='off'?'':mode==='ask'?'?':'ON'})
  window.close()
 }catch(err){document.querySelector('output').textContent=err.message}
}
el('bypass').onclick=async()=>{await chrome.storage.local.set({bypass:true});window.close()}
el('recover').onclick=async()=>{
 try{await chrome.runtime.sendMessage({reset:true})}catch{}
 await statusLine()
}
chrome.runtime.sendNativeMessage('com.kestrel.launcher',{command:'status'}).then(()=>{
 el('connection').after(document.createTextNode(' · launcher ready'))
}).catch(()=>el('connection').after(document.createTextNode(' · launcher unavailable. Run Kestrel setup and reload the extension.')))
