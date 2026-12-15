chrome.runtime.onInstalled.addListener(()=>chrome.contextMenus.create({id:'twinport',title:'Send link to TwinPort',contexts:['link'],targetUrlPatterns:['http://*/*','https://*/*']}));
chrome.contextMenus.onClicked.addListener(async info=>{
 if(info.menuItemId!=='twinport')return;
 try{
 const r=await fetch('http://127.0.0.1:49330/review',{method:'POST',body:info.linkUrl});
 if(!r.ok)throw Error();
 }catch{chrome.notifications.create({type:'basic',title:'TwinPort',message:'Open TwinPort 2 and send the link again.',iconUrl:'mark.png'})}
});
