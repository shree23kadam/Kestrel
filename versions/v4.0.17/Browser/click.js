(()=>{
 if(chrome.extension.inIncognitoContext)return
 let enabled=false,skips=[]
 function update(p){
  enabled=p.mode==='review'&&Number(p.min||0)===0
  skips=(p.sites||'').toLowerCase().split(/[,\s]+/).filter(Boolean)
 }
 const refresh=()=>chrome.storage.local.get(['mode','min','sites']).then(update)
 refresh()
 chrome.storage.onChanged.addListener(refresh)
 window.addEventListener('click',e=>{
  if(!enabled||!e.isTrusted||e.defaultPrevented||e.button!==0||e.altKey||e.ctrlKey||e.shiftKey||e.metaKey)return
  const a=e.composedPath().find(n=>n instanceof HTMLAnchorElement)
  if(!a||!a.href||!/^https?:$/.test(a.protocol)||a.username||a.password)return
  if(!a.hasAttribute('download')&&!/\.(?:zip|rar|7z|tar|tgz|gz|bz2|xz|zst|iso|exe|msi|msix|apk|dmg|deb|rpm|bin|cab|img)$/i.test(a.pathname))return
  if([location.hostname,a.hostname].some(h=>skips.some(s=>h===s||h.endsWith('.'+s))))return
  const url=a.href
  e.preventDefault()
  e.stopImmediatePropagation()
  chrome.runtime.sendMessage({action:'direct',url}).then(ok=>{if(!ok)location.assign(url)})
 },true)
})()
