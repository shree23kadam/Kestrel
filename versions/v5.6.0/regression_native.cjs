// Disposable browser profiles; never modifies an existing browser profile.
const {chromium}=require(process.env.KESTREL_PLAYWRIGHT||'C:/Users/shree/AppData/Roaming/npm/node_modules/@playwright/mcp/node_modules/playwright')
const fs=require('fs'),path=require('path'),os=require('os'),assert=require('assert')
;(async()=>{
 const extension=path.join(process.env.LOCALAPPDATA,'Programs/Kestrel/Browser')
 const manifest=JSON.parse(fs.readFileSync(path.join(process.env.LOCALAPPDATA,'Programs/Kestrel/Native/com.kestrel.launcher.json')))
 for(const [name,exe] of [
  ['Chromium',path.join(process.env.LOCALAPPDATA,'ms-playwright/chromium-1248/chrome-win64/chrome.exe')],
  ['Brave','C:/Program Files/BraveSoftware/Brave-Browser/Application/brave.exe'],
  ['Edge','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'],
  ['Chrome','C:/Program Files/Google/Chrome/Application/chrome.exe']]){
  const profile=fs.mkdtempSync(path.join(os.tmpdir(),'kestrel-native-'))
  let context
  try{
   context=await chromium.launchPersistentContext(profile,{executablePath:exe,headless:true,ignoreDefaultArgs:["--disable-extensions"],args:name==='Chrome'?['--enable-unsafe-extension-debugging']:['--disable-extensions-except='+extension,'--load-extension='+extension]})
   if(name==='Chrome'){const cdp=await context.browser().newBrowserCDPSession();const loaded=await cdp.send('Extensions.loadUnpacked',{path:extension});const page=await context.newPage();await page.goto('chrome-extension://'+loaded.id+'/popup.html');const reply=await page.evaluate(()=>chrome.runtime.sendNativeMessage('com.kestrel.launcher',{command:'status'}));assert.equal(reply.ok,true);assert.equal('chrome-extension://'+loaded.id+'/',manifest.allowed_origins[0]);console.log('PASS installed shared extension identity and native host:',name);continue}
   const worker=context.serviceWorkers()[0]||await context.waitForEvent('serviceworker',{timeout:10000})
   assert.equal('chrome-extension://'+new URL(worker.url()).host+'/',manifest.allowed_origins[0])
   const reply=await worker.evaluate(()=>chrome.runtime.sendNativeMessage('com.kestrel.launcher',{command:'status'}))
   assert.equal(reply.ok,true)
   console.log('PASS installed shared extension identity and native host:',name)
  }finally{
   if(context)await context.close()
   assert(profile.startsWith(path.join(os.tmpdir(),'kestrel-native-')))
   fs.rmSync(profile,{recursive:true,force:true})
  }
 }
})().catch(e=>{console.error(e);process.exitCode=1})



