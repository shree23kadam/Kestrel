// Real Brave + exact packaged desktop executable, isolated profile and fixture bytes.
// Extra checks over regression_desktop_e2e.cjs: stale handoff auto-heal and the popup
// "Fix stuck handoffs" reset path against a real extension service worker.
const {chromium}=require(process.env.KESTREL_PLAYWRIGHT||'C:/Users/shree/AppData/Roaming/npm/node_modules/@playwright/mcp/node_modules/playwright')
const fs=require('fs'),path=require('path'),os=require('os'),http=require('http'),assert=require('assert')
const crypto=require('crypto'),{spawn,execFileSync}=require('child_process')
const delay=ms=>new Promise(r=>setTimeout(r,ms))
;(async()=>{
 const exe=path.resolve(process.env.KESTREL_EXE||'')
 assert(fs.statSync(exe).isFile(),'Set KESTREL_EXE to the packaged desktop executable')
 const sharedExt=process.env.KESTREL_SHARED_EXT||path.join(process.env.LOCALAPPDATA,'Programs/Kestrel/Browser')
 const brave=process.env.KESTREL_BRAVE||'C:/Program Files/BraveSoftware/Brave-Browser/Application/brave.exe'
 assert(fs.statSync(brave).isFile(),'Brave executable not found')
 const ip=process.env.KESTREL_FIXTURE_IP,adapter=process.env.KESTREL_FIXTURE_ADAPTER
 assert(ip&&adapter,'Set fixture IPv4 address and adapter name')
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'kestrel-brave-e2e-'))
 const home=path.join(root,'Kestrel/4.0.0'),out=path.join(root,'output'),ext=path.join(root,'extension')
 fs.mkdirSync(home,{recursive:true});fs.mkdirSync(out)
 fs.cpSync(sharedExt,ext,{recursive:true})
 const manifest=JSON.parse(fs.readFileSync(path.join(ext,'manifest.json')))
 const extVersion=manifest.version
 assert.match(extVersion,/^\d+\.\d+\.\d+$/)
 manifest.permissions.push('downloads');manifest.optional_permissions=[]
 fs.writeFileSync(path.join(ext,'manifest.json'),JSON.stringify(manifest))
 const bytes=Buffer.alloc(4*1024*1024,79),hash=b=>crypto.createHash('sha256').update(b).digest('hex')
 fs.writeFileSync(path.join(home,'preferences.json'),JSON.stringify({folder:out,output:'auto',autoStart:true,protection:'off',browserPlan:{names:[adapter],mode:'auto',strategy:'smart'}}))
 let ctx,app,file
 try{
  ctx=await chromium.launchPersistentContext(path.join(root,'browser'),{executablePath:brave,headless:true,
   ignoreDefaultArgs:['--disable-extensions'],args:['--disable-extensions-except='+ext,'--load-extension='+ext]})
  const worker=ctx.serviceWorkers()[0]||await ctx.waitForEvent('serviceworker')
  const origin=new URL(worker.url()).origin==='null'?'chrome-extension://'+new URL(worker.url()).host:new URL(worker.url()).origin
  fs.writeFileSync(path.join(home,'direct-origin.txt'),origin)
  await delay(1500) // let onInstalled finish so it does not overwrite mode:'review'
  await worker.evaluate(()=>chrome.storage.local.set({mode:'review',min:0,sites:''}))
  // Stale claiming handoff older than MAX_AGE (15 min) must self-heal, not wedge capture.
  await worker.evaluate(()=>chrome.storage.local.set({'handoff:999999':{
   id:'f'.repeat(32),phase:'claiming',started:new Date(Date.now()-20*60*1000).toISOString(),warned:true},
   outcome:'Open Kestrel and retry pending handoffs before resuming browser downloads.'}))
  // Opening the real popup sends {retry:true} -> recover() clears the expired claim.
  const popup=await ctx.newPage()
  await popup.goto(origin+'/popup.html')
  let healed={}
  for(let n=0;n<30;n++){
   healed=await worker.evaluate(()=>chrome.storage.local.get(null))
   if(!Object.keys(healed).some(k=>k.startsWith('handoff:')))break
   await delay(200)
  }
  assert.equal(Object.keys(healed).filter(k=>k.startsWith('handoff:')).length,0,'Stale handoff must self-heal on popup open')
  assert.equal(healed.outcome,'Stuck handoff cleared. Browser download resumed.')
  await popup.close()
  app=spawn(exe,['--startup'],{env:{...process.env,LOCALAPPDATA:root},windowsHide:true,stdio:'ignore'})
  let ready=false
  for(let n=0;n<100;n++){
   const expected=process.env.KESTREL_VERSION||/VERSION\s*=\s*['"]([^'"]+)['"]/.exec(fs.readFileSync(path.join(__dirname,'updater.py'),'utf8'))[1]
   try{const r=await fetch('http://127.0.0.1:49371/status',{method:'POST',headers:{Origin:origin},body:'1'});if(r.ok){assert.equal((await r.json()).appVersion,expected);ready=true;break}}catch{}
   await delay(300)
  }
  assert(ready,'Packaged desktop did not start')
  file=http.createServer((req,res)=>{
   const match=/bytes=(\d+)-(\d*)/.exec(req.headers.range||'')
   const first=match?Number(match[1]):0,last=match&&match[2]?Number(match[2]):bytes.length-1
   res.statusCode=match?206:200
   res.setHeader('Accept-Ranges','bytes');res.setHeader('Content-Disposition','attachment; filename="brave-fixture.bin"');res.setHeader('Content-Length',last-first+1)
   if(match)res.setHeader('Content-Range',`bytes ${first}-${last}/${bytes.length}`)
   if(req.method==='HEAD')return res.end()
   let pos=first
   const timer=setInterval(()=>{const end=Math.min(last+1,pos+65536);res.write(bytes.subarray(pos,end));pos=end;if(pos>last){clearInterval(timer);res.end()}},10)
   res.on('close',()=>clearInterval(timer))
  });await new Promise(r=>file.listen(0,'0.0.0.0',r))
  const page=await ctx.newPage()
  await page.goto(`http://${ip}:${file.address().port}/brave-fixture.bin`,{timeout:5000}).catch(()=>{})
  let job
  for(let n=0;n<300;n++){
   const jobs=fs.readdirSync(home).filter(f=>/^job-.*\.json$/.test(f))
   assert(jobs.length<=1,'Duplicate desktop job')
   if(jobs.length){try{job=JSON.parse(fs.readFileSync(path.join(home,jobs[0])))}catch{}}
   if(job?.state==='Complete')break
   if(job?.state==='Failed')throw Error(job.message)
   await delay(200)
  }
  assert.equal(job?.state,'Complete',JSON.stringify(job))
  assert.equal(path.basename(job.result),'brave-fixture.bin')
  assert.equal(hash(fs.readFileSync(job.result)),hash(bytes))
  const downloads=await worker.evaluate(()=>chrome.downloads.search({}))
  assert.equal(downloads.length,1);assert.equal(downloads[0].state,'interrupted')
  const storage=await worker.evaluate(()=>chrome.storage.local.get(null))
  assert.equal(Object.keys(storage).filter(k=>k.startsWith('handoff:')).length,0,'Stale handoff must self-heal')
  assert.equal(storage.outcome,'Accepted by Kestrel. Browser copy cancelled.')

  // Real popup "Fix stuck handoffs" button clears a fresh pending claim.
  await worker.evaluate(()=>chrome.storage.local.set({'handoff:999998':{
   id:'a'.repeat(32),phase:'claiming',started:new Date().toISOString(),warned:true},
   outcome:'Open Kestrel and retry pending handoffs before resuming browser downloads.'}))
  const popup2=await ctx.newPage()
  await popup2.goto(origin+'/popup.html')
  assert.match(await popup2.textContent('#recover'),/Fix stuck handoffs \(1\)/)
  await popup2.click('#recover')
  let after
  for(let n=0;n<30;n++){
   after=await worker.evaluate(()=>chrome.storage.local.get(null))
   if(!Object.keys(after).some(k=>k.startsWith('handoff:')))break
   await delay(200)
  }
  assert.equal(Object.keys(after).filter(k=>k.startsWith('handoff:')).length,0,'Reset must clear stuck handoffs')
  assert.equal(after.outcome,'Pending handoffs reset. Browser downloads resumed.')
  assert.match(await popup2.textContent('#recover'),/^Fix stuck handoffs$/)
  await popup2.close()
  console.log('PASS real Brave + packaged desktop: shared',extVersion,'extension, stale handoff self-heal, exact bytes',hash(bytes),'and popup reset')
 }finally{
  if(ctx)await ctx.close()
  if(app&&!app.killed){try{execFileSync('taskkill',['/PID',String(app.pid),'/T','/F'],{windowsHide:true,stdio:'ignore'})}catch{}}
  if(file)await new Promise(r=>file.close(r))
  await delay(1000)
  assert(root.startsWith(path.join(os.tmpdir(),'kestrel-brave-e2e-')))
  fs.rmSync(root,{recursive:true,force:true,maxRetries:10,retryDelay:300})
 }
})().catch(e=>{console.error(e);process.exitCode=1})
