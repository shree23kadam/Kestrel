function excludedSites(raw){
 const hosts=new Set()
 for(const site of (raw||'').split(/[,\s]+/).filter(Boolean)){
  try{
   const u=new URL(site.includes('://')?site:'https://'+site)
   if(/^https?:$/.test(u.protocol)&&u.hostname)hosts.add(u.hostname.replace(/\.+$/,''))
  }catch{}
 }
 return [...hosts]
}
function excludedHost(host,sites){
 const h=host.toLowerCase().replace(/\.+$/,'')
 return sites.some(s=>h===s||h.endsWith('.'+s))
}
