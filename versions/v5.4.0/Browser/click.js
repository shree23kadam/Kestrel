(()=>{
 if(chrome.extension.inIncognitoContext)return
 let enabled=false,skips=[]
 function update(p){
  enabled=p.mode==='review'&&Number(p.min||0)===0
  skips=excludedSites(p.sites)
 }
 const refresh=()=>chrome.storage.local.get(['mode','min','sites']).then(update)
 refresh()
 chrome.storage.onChanged.addListener(refresh)
 window.addEventListener('click',e=>{
  if(!enabled||!e.isTrusted||e.defaultPrevented||e.button!==0||e.altKey||e.ctrlKey||e.shiftKey||e.metaKey)return
  const a=e.composedPath().find(n=>n instanceof HTMLAnchorElement)
  if(!a||!a.href||!/^https?:$/.test(a.protocol)||a.username||a.password)return
  if(!a.hasAttribute('download')&&!/\.(?:zip|rar|7z|tar|tgz|gz|bz2|xz|zst|iso|exe|msi|msix|apk|dmg|deb|rpm|bin|cab|img)$/i.test(a.pathname))return
  if([location.hostname,a.hostname].some(h=>excludedHost(h,skips)))return
  const url=a.href
  e.preventDefault()
  e.stopImmediatePropagation()
  const fallback=()=>{
   const link=document.createElement('a')
   link.href=url
   if(a.hasAttribute('download'))link.download=a.download
   link.click()
  }
  try{chrome.runtime.sendMessage({action:'direct',url}).then(ok=>{if(!ok)fallback()},fallback)}
  catch{fallback()}
 },true)
})()
