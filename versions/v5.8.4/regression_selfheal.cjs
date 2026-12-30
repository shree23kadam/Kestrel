const vm=require('vm'),fs=require('fs'),assert=require('assert')
const event=()=>({addListener(){},hasListener(){return false}})
const source=fs.readFileSync('Browser/domains.js','utf8')+'\n'+fs.readFileSync('Browser/send.js','utf8')
function harness({pending=false,expired=false,paused=false}={}){
 let data={},resumed=0,notes=[],requests=0
 let d={id:7,url:'https://example.org/a.zip',finalUrl:'https://example.org/a.zip',filename:'C:/Downloads/a.zip',startTime:expired?new Date(Date.now()-30*60*1000).toISOString():new Date().toISOString(),state:'in_progress',totalBytes:300,paused}
 const chrome={runtime:{id:'test',onInstalled:event(),onStartup:event(),onMessage:event(),sendNativeMessage:async()=>({})},
  contextMenus:{removeAll(){},create(){},onClicked:event()},
  permissions:{onAdded:event(),contains:async()=>true,request:async()=>{requests++;return true}},
  alarms:{onAlarm:event(),get:async()=>({name:'recover'})},
  notifications:{create:async n=>{notes.push(n.message);return 'id'},onButtonClicked:event()},
  action:{setBadgeText:async()=>{}},
  storage:{local:{get:async q=>typeof q==='string'?{[q]:data[q]}:q===null?{...data}:{...q,...data},set:async q=>Object.assign(data,q),remove:async k=>{delete data[k]}}},
  downloads:{onCreated:event(),search:async()=>[{...d}],pause:async()=>{d.paused=true},resume:async()=>{d.paused=false;resumed++},cancel:async()=>{d.state='interrupted'}}}
 const fetch=async url=>{
  const path=url.split('/').pop()
  if(path==='status')return {status:200,ok:true,text:async()=>'',json:async()=>({protocol:1,minProtocol:1,maxProtocol:1,ownership:2})}
  const status=pending?202:404
  return {status,ok:status<300,text:async()=>'a'.repeat(32),json:async()=>({})}
 }
 const c=vm.createContext({chrome,fetch,URL,AbortSignal,crypto:require('crypto').webcrypto,setTimeout:(f)=>setTimeout(f,0),importScripts(){},Date})
 vm.runInContext(source,c)
 return {c,data,get resumed(){return resumed},get notes(){return notes},get requests(){return requests},get d(){return d}}
}
;(async()=>{
 // An expired handoff must self-heal on recover without DevTools.
 let h=harness({pending:true,expired:true,paused:true})
 h.data['handoff:7']={id:'b'.repeat(32),phase:'claiming',started:h.d.startTime,warned:true}
 h.data.outcome='Open Kestrel and retry pending handoffs before resuming browser downloads.'
 await h.c.recover()
 assert.equal(Object.keys(h.data).filter(k=>k.startsWith('handoff:')).length,0)
 assert.equal(h.resumed,1)
 assert.equal(h.d.paused,false)
 assert.equal(h.data.outcome,'Stuck handoff cleared. Browser download resumed.')
 assert(h.notes.some(m=>m.includes('Stuck handoff cleared')))
 console.log('PASS expired handoff self-heals and resumes browser download')
 // A pending review must not leave a false error status or stuck key after the wait loop.
 h=harness({pending:true,expired:false})
 h.data.mode='review'
 await h.c.processDownload(7)
 assert.equal(h.d.paused,true)
 assert.equal(h.data['handoff:7']?.phase,'claiming')
 assert.equal(h.data.outcome,'Waiting for your decision in the Kestrel download window.')
 console.log('PASS pending review reports waiting state instead of a false error')
 // Explicit reset clears every handoff and resumes paused downloads.
 h=harness({pending:true,expired:false,paused:true})
 h.data['handoff:7']={id:'b'.repeat(32),phase:'claiming',started:h.d.startTime}
 await h.c.reset()
 assert.equal(Object.keys(h.data).filter(k=>k.startsWith('handoff:')).length,0)
 assert.equal(h.resumed,1)
 assert.equal(h.data.outcome,'Pending handoffs reset. Browser downloads resumed.')
 console.log('PASS Fix stuck handoffs clears pending state and resumes browser downloads')
 // Missing permission is announced once, with an actionable message.
 h=harness()
 const without=h.c.chrome.permissions.contains
 h.c.chrome.permissions.contains=async()=>false
 await h.c.processDownload(7)
 assert.equal(h.data.outcome,'Download permission is required for Kestrel capture. Keep the download in your browser.')
 assert(h.notes.some(m=>m.includes('Downloads permission')))
 await h.c.processDownload(7)
 assert.equal(h.notes.filter(m=>m.includes('Downloads permission')).length,1)
 console.log('PASS permission denial shows an actionable, throttled notification')
})().catch(e=>{console.error(e);process.exitCode=1})
