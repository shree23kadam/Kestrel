const el=id=>document.getElementById(id)
async function connectionStatus(){
 const status=el('connection')
 try{
  const r=await fetch('http://127.0.0.1:49371/status',{method:'POST',body:'1',signal:AbortSignal.timeout(2500)})
  if(!r.ok){status.textContent='Connection status unavailable';return}
  const info=await r.json()
  if(info.protocol!==1||typeof info.appVersion!=='string')throw Error()
  status.textContent='Connected to Kestrel '+info.appVersion
 }catch{status.textContent='Open Kestrel to connect'}
}
connectionStatus()
chrome.storage.local.get({mode:'off',min:0,sites:''}).then(p=>{for(const k in p)el(k).value=p[k]})
document.querySelector('form').onsubmit=async e=>{
 e.preventDefault()
 const mode=el('mode').value, perm={permissions:['downloads']}
 try{
 if(mode!=='off'&&!await chrome.permissions.request(perm))throw Error('Download permission is needed for capture.')
 await chrome.storage.local.set({mode,min:Number(el('min').value),sites:excludedSites(el('sites').value).join(', ')})
 if(mode==='off'&&await chrome.permissions.contains(perm))await chrome.permissions.remove(perm)
 await chrome.action.setBadgeText({text:mode==='off'?'':mode==='ask'?'?':'ON'})
 window.close()
 }catch(err){document.querySelector('output').textContent=err.message}
}
