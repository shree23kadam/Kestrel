const {chromium}=require(process.env.KESTREL_PLAYWRIGHT||'C:/Users/shree/AppData/Roaming/npm/node_modules/@playwright/mcp/node_modules/playwright')
const http=require('http'),fs=require('fs'),os=require('os'),path=require('path'),assert=require('assert')
;(async()=>{
 let ctx,app,file
 const profile=fs.mkdtempSync(path.join(os.tmpdir(),'kestrel-browser-'))
 let accepted=0,online=true,owned=new Set()
 try{
 app=http.createServer((req,res)=>{
  let body='';req.on('data',b=>body+=b);req.on('end',()=>{
   if(!online){res.statusCode=503;return res.end()}
   if(req.url==='/status')return res.end(JSON.stringify({protocol:1,appVersion:'5.6.0',ownership:2}))
   if(req.url==='/ownership'){res.statusCode=owned.has(JSON.parse(body).id)?201:404;return res.end('a'.repeat(32))}
   if(req.url==='/claim'){owned.add(JSON.parse(body).id);accepted++;res.statusCode=201;return res.end('a'.repeat(32))}
   res.statusCode=404;res.end()
  })
 });await new Promise((r,j)=>app.once('error',j).listen(0,'127.0.0.1',r))
 file=http.createServer((req,res)=>{
  res.setHeader('Content-Disposition','attachment; filename="fixture.bin"')
  res.setHeader('Content-Length',64*1024*1024)
  const timer=setInterval(()=>res.write(Buffer.alloc(65536,42)),100)
  res.on('close',()=>clearInterval(timer))
 });await new Promise(r=>file.listen(0,'127.0.0.1',r))
 const ext=path.join(profile,'extension')
 fs.cpSync(path.join(__dirname,'Browser'),ext,{recursive:true})
 for(const f of ['send.js','popup.js','manifest.json']){
  const target=path.join(ext,f)
  fs.writeFileSync(target,fs.readFileSync(target,'utf8').replaceAll('49371',String(app.address().port)))
 }
 const manifest=path.join(ext,'manifest.json')
 const config=JSON.parse(fs.readFileSync(manifest,'utf8'))
 config.permissions.push('downloads');config.optional_permissions=[]
 fs.writeFileSync(manifest,JSON.stringify(config))
 const name=process.env.KESTREL_BROWSER||'Chromium'
 const executablePath={Chromium:path.join(process.env.LOCALAPPDATA,'ms-playwright/chromium-1248/chrome-win64/chrome.exe'),Chrome:'C:/Program Files/Google/Chrome/Application/chrome.exe',Brave:'C:/Program Files/BraveSoftware/Brave-Browser/Application/brave.exe',Edge:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'}[name]
 ctx=await chromium.launchPersistentContext(profile,{executablePath,headless:true,ignoreDefaultArgs:['--disable-extensions'],args:name==='Chrome'?['--enable-unsafe-extension-debugging']:['--disable-extensions-except='+ext,'--load-extension='+ext]})
 if(name==='Chrome'){const cdp=await ctx.browser().newBrowserCDPSession();await cdp.send('Extensions.loadUnpacked',{path:ext})}
 console.log('Browser:',name)
 let worker=ctx.serviceWorkers()[0]||await ctx.waitForEvent('serviceworker')
 const popup=await ctx.newPage()
 await popup.goto(worker.url().replace('send.js','popup.html'))
 await popup.locator('#mode').selectOption('review')
 await popup.locator('form button').last().click()
 for(let i=0;i<50;i++){
  const mode=await worker.evaluate(async()=>(await chrome.storage.local.get('mode')).mode)
  if(mode==='review')break
  await new Promise(r=>setTimeout(r,100))
 }
 assert.equal(await worker.evaluate(async()=>(await chrome.storage.local.get('mode')).mode),'review','Popup must save capture preferences')
 const page=await ctx.newPage()
 await page.goto('http://127.0.0.1:'+file.address().port+'/fixture',{timeout:5000}).catch(()=>{})
 for(let i=0;i<100;i++){
  const result=await worker.evaluate(async()=>({p:await chrome.storage.local.get(null),d:await chrome.downloads.search({})}))
  if(result.p.outcome==='Accepted by Kestrel. Browser copy cancelled.'){
   assert.equal(accepted,1)
   assert.equal(result.d[0].state,'interrupted')
   console.log('PASS actual Chromium download paused and cancelled after ownership')
   break
  }
  await new Promise(r=>setTimeout(r,200))
 }
 assert.equal(accepted,1)
 async function start(label){
  const page=await ctx.newPage()
  await page.goto('http://127.0.0.1:'+file.address().port+'/'+label,{timeout:5000}).catch(()=>{})
 }
 async function waitFor(check,tries=250){
  let last
  for(let i=0;i<tries;i++){
   last=await worker.evaluate(async()=>({p:await chrome.storage.local.get(null),d:await chrome.downloads.search({})}))
   if(check(last))return last
   await new Promise(r=>setTimeout(r,100))
  }
  throw Error('Browser workflow timed out')
 }
 await Promise.all([start('parallel-a'),start('parallel-b')])
 await waitFor(r=>r.d.filter(d=>d.state==='interrupted').length===3)
 assert.equal(accepted,3)
 console.log('PASS simultaneous Chromium downloads')
 await worker.evaluate(()=>chrome.storage.local.set({bypass:true}))
 await Promise.all([start('bypass-a'),start('bypass-b')])
 await waitFor(r=>r.d.filter(d=>d.state==='interrupted').length===4)
 assert.equal(accepted,4)
 assert.equal((await worker.evaluate(()=>chrome.downloads.search({state:'in_progress'}))).length,1)
 console.log('PASS one-download bypass consumed once during simultaneous downloads')
 await worker.evaluate(async()=>{for(const d of await chrome.downloads.search({state:'in_progress'}))await chrome.downloads.cancel(d.id);await chrome.storage.local.set({sites:'127.0.0.1'})})
 await start('excluded')
 await new Promise(r=>setTimeout(r,500))
 assert.equal(accepted,4)
 assert.equal((await worker.evaluate(()=>chrome.downloads.search({state:'in_progress'}))).length,1)
 console.log('PASS excluded site stays in browser')
 await worker.evaluate(async()=>{for(const d of await chrome.downloads.search({state:'in_progress'}))await chrome.downloads.cancel(d.id);await chrome.storage.local.set({sites:''})})
 online=false
 await start('offline')
 await waitFor(r=>r.p.outcome==='Kept in browser. Open or update Kestrel if capture was expected.'&&r.d.some(d=>d.state==='in_progress'&&!d.paused))
 assert.equal(accepted,4)
 console.log('PASS offline desktop resumes browser transfer')
 }finally{
  if(ctx)await ctx.close()
  if(app)await new Promise(r=>app.close(r))
  if(file)await new Promise(r=>file.close(r))
  fs.rmSync(profile,{recursive:true,force:true})
 }
})().catch(e=>{console.error(e);process.exitCode=1})
