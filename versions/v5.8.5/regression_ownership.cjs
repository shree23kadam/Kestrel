const vm=require('vm'),fs=require('fs'),assert=require('assert')
const event=()=>({addListener(){},hasListener(){return false}})
async function run({lost=false,cancelFails=false,restart=false,decline=false,removed=false,removeOnRetry=false,permission=true}={}){
 let data={},owned=false,claims=0,cancelled=0,resumed=0,deleted=false
 let d={id:1,url:'https://example.org/a.zip',finalUrl:'https://example.org/final.zip',filename:'C:/Downloads/a.zip',startTime:'today',state:'in_progress',totalBytes:300,paused:false}
 const chrome={runtime:{id:'test',onInstalled:event(),onStartup:event(),onMessage:event(),sendNativeMessage:async()=>({ok:true})},
 contextMenus:{onClicked:event()},permissions:{onAdded:event(),contains:async()=>permission},alarms:{onAlarm:event(),get:async()=>({})},
 notifications:{create:async()=>{},onButtonClicked:event()},
 storage:{local:{get:async q=>typeof q==='string'?{[q]:data[q]}:q===null?{...data}:{...q,...data},set:async q=>Object.assign(data,q),remove:async k=>{delete data[k]}}},
 downloads:{onCreated:event(),search:async()=>[{...d}],pause:async()=>{d.paused=true},resume:async()=>{d.paused=false;resumed++},cancel:async()=>{cancelled++;if(cancelFails){if(removeOnRetry)deleted=true;throw Error();}d.state='interrupted'}}}
 const fetch=async(url,opt)=>{
 const path=url.split('/').pop()
 const body=JSON.parse(opt.body)
 const response=(status,payload)=>({status,ok:status<300,text:async()=>payload,json:async()=>payload})
 if(path==='status')return response(200,{protocol:1,minProtocol:1,maxProtocol:1,ownership:2})
 if(path==='ownership')return response(deleted?204:owned?201:404,'a'.repeat(32))
 if(path==='claim'){
  claims++;assert.equal(body.filename,'a.zip');assert.equal(body.url,d.finalUrl)
  if(decline)return response(204)
  owned=true;deleted=removed
  if(lost){lost=false;throw Error('lost reply')}
  return response(201,'a'.repeat(32))
 }
 throw Error(path)
 }
 const context={chrome,fetch,URL,AbortSignal,crypto:require('crypto').webcrypto,setTimeout:(f)=>setTimeout(f,0),importScripts(){}}
 const source=fs.readFileSync('Browser/domains.js','utf8')+'\n'+fs.readFileSync('Browser/send.js','utf8')
 let c=vm.createContext({...context})
 vm.runInContext(source,c)
 data.mode='review';data.min=0;data.sites=''
 await c.processDownload(1)
 if(restart){c=vm.createContext({...context});vm.runInContext(source,c)}
 if(owned&&d.state==='in_progress'){cancelFails=false;await c.recover()}
 if(!permission){assert.equal(claims,0);assert.equal(cancelled,0);assert.equal(d.paused,false);return}
 assert.equal(claims,1)
 if(decline||removed||removeOnRetry){assert.equal(resumed,1);assert.equal(cancelled,removeOnRetry?1:0)}
 else {assert.equal(d.state,'interrupted');assert(cancelled>=1)}
 assert.equal(Object.keys(data).filter(k=>k.startsWith('handoff:')).length,0)
}
;(async()=>{
 for(const options of [{},{lost:true,restart:true},{cancelFails:true,restart:true},{decline:true},{removed:true},{cancelFails:true,removeOnRetry:true,restart:true},{permission:false}])await run(options)
 console.log('PASS ownership, lost acknowledgement, worker restart, cancellation retry, declined/removed handoff, permission denial')
})().catch(e=>{console.error(e);process.exitCode=1})
