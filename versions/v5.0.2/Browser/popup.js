const el=id=>document.getElementById(id)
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
