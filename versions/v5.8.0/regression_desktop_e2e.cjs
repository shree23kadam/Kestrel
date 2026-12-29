// Real packaged desktop + real Chromium, isolated app/browser profiles and fixture bytes.
const {chromium}=require(process.env.KESTREL_PLAYWRIGHT||'C:/Users/shree/AppData/Roaming/npm/node_modules/@playwright/mcp/node_modules/playwright')
const fs=require('fs'),path=require('path'),os=require('os'),http=require('http'),assert=require('assert'),crypto=require('crypto'),{spawn,execFileSync}=require('child_process')
const delay=ms=>new Promise(r=>setTimeout(r,ms))
;(async()=>{
 const exe=path.resolve(process.env.KESTREL_EXE||'')
 assert(fs.statSync(exe).isFile(),'Set KESTREL_EXE to the packaged desktop executable')
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'kestrel-desktop-e2e-'))
 const home=path.join(root,'Kestrel/4.0.0'),out=path.join(root,'output'),ext=path.join(root,'extension')
 fs.mkdirSync(home,{recursive:true});fs.mkdirSync(out)
 fs.cpSync(path.join(__dirname,'Browser'),ext,{recursive:true})
 const manifest=JSON.parse(fs.readFileSync(path.join(ext,'manifest.json')))
 manifest.permissions.push('downloads');manifest.optional_permissions=[]
 fs.writeFileSync(path.join(ext,'manifest.json'),JSON.stringify(manifest))
 const bytes=Buffer.alloc(4*1024*1024,73),hash=b=>crypto.createHash('sha256').update(b).digest('hex')
 const ip=process.env.KESTREL_FIXTURE_IP,adapter=process.env.KESTREL_FIXTURE_ADAPTER
 assert(ip&&adapter,'Set fixture IPv4 address and adapter name')
 fs.writeFileSync(path.join(home,'preferences.json'),JSON.stringify({folder:out,output:'auto',autoStart:true,protection:'off',browserPlan:{names:[adapter],mode:'auto',strategy:'smart'}}))
 let ctx,app,file
 try{
  ctx=await chromium.launchPersistentContext(path.join(root,'browser'),{executablePath:path.join(process.env.LOCALAPPDATA,'ms-playwright/chromium-1248/chrome-win64/chrome.exe'),headless:true,ignoreDefaultArgs:['--disable-extensions'],args:['--disable-extensions-except='+ext,'--load-extension='+ext]})
  const worker=ctx.serviceWorkers()[0]||await ctx.waitForEvent('serviceworker')
  const origin=new URL(worker.url()).origin==='null'?'chrome-extension://'+new URL(worker.url()).host:new URL(worker.url()).origin
  fs.writeFileSync(path.join(home,'direct-origin.txt'),origin)
  await worker.evaluate(()=>chrome.storage.local.set({mode:'review',min:0,sites:''}))
  app=spawn(exe,['--startup'],{env:{...process.env,LOCALAPPDATA:root},windowsHide:true,stdio:'ignore'})
  let ready=false
  for(let n=0;n<100;n++){
   const expected=process.env.KESTREL_VERSION||/VERSION\s*=\s*['"]([^'"]+)['"]/.exec(fs.readFileSync(path.join(__dirname,'updater.py'),'utf8'))[1]
   try{const r=await fetch('http://127.0.0.1:49371/status',{method:'POST',headers:{Origin:origin},body:'1'});if(r.ok){assert.equal((await r.json()).appVersion,expected);ready=true;break}}catch{}
   await delay(300)
  }
  assert(ready,'Desktop did not start')
  file=http.createServer((req,res)=>{
   const match=/bytes=(\d+)-(\d*)/.exec(req.headers.range||'')
   const first=match?Number(match[1]):0,last=match&&match[2]?Number(match[2]):bytes.length-1
   res.statusCode=match?206:200
   res.setHeader('Accept-Ranges','bytes');res.setHeader('Content-Disposition','attachment; filename="fixture.bin"');res.setHeader('Content-Length',last-first+1)
   if(match)res.setHeader('Content-Range',`bytes ${first}-${last}/${bytes.length}`)
   if(req.method==='HEAD')return res.end()
   let pos=first
   const timer=setInterval(()=>{const end=Math.min(last+1,pos+65536);res.write(bytes.subarray(pos,end));pos=end;if(pos>last){clearInterval(timer);res.end()}},10)
   res.on('close',()=>clearInterval(timer))
  });await new Promise(r=>file.listen(0,'0.0.0.0',r))
  const page=await ctx.newPage()
  await page.goto(`http://${ip}:${file.address().port}/fixture.bin`,{timeout:5000}).catch(()=>{})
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
  assert.equal(path.basename(job.result),'fixture.bin')
  assert.equal(hash(fs.readFileSync(job.result)),hash(bytes))
  const downloads=await worker.evaluate(()=>chrome.downloads.search({}))
  assert.equal(downloads.length,1);assert.equal(downloads[0].state,'interrupted')
  assert.equal(Object.keys(await worker.evaluate(()=>chrome.storage.local.get(null))).filter(k=>k.startsWith('handoff:')).length,0)
  console.log('PASS real desktop/browser acceptance: one job, browser cancellation, filename and SHA-256:',hash(bytes))
 }finally{
  if(ctx)await ctx.close()
  if(app&&!app.killed){try{execFileSync('taskkill',['/PID',String(app.pid),'/T','/F'],{windowsHide:true,stdio:'ignore'})}catch{}}
  if(file)await new Promise(r=>file.close(r))
  await delay(1000)
  assert(root.startsWith(path.join(os.tmpdir(),'kestrel-desktop-e2e-')))
  fs.rmSync(root,{recursive:true,force:true,maxRetries:10,retryDelay:300})
 }
})().catch(e=>{console.error(e);process.exitCode=1})
