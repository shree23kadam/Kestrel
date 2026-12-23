const vm=require('vm'),fs=require('fs')
const ev={addListener(){},hasListener(){return false}}
let log=[],status=204,p={mode:'review',min:0,sites:''},d={id:1,url:'https://example.org/test.zip',state:'in_progress',totalBytes:100}
const chrome={runtime:{id:'test',onMessage:{addListener(f){global.direct=f}},onInstalled:ev},contextMenus:{onClicked:ev},permissions:{onAdded:ev},storage:{local:{get:async()=>p}},notifications:{onButtonClicked:ev,create:async(...args)=>log.push('notification')},downloads:{onCreated:ev,search:async()=>[d],pause:async()=>log.push('pause'),cancel:async()=>log.push('cancel'),erase:async()=>log.push('erase'),resume:async()=>log.push('resume')}}
let c={importScripts:()=>{},setTimeout,chrome,AbortSignal,URL,fetch:async()=>{if(!status)throw Error();return {ok:status<300,status}}}
vm.runInNewContext(fs.readFileSync('Browser/domains.js','utf8')+'\n'+fs.readFileSync('Browser/send.js','utf8'),c)
;(async()=>{
for(status of [201,204,400,0]){
 log=[];await c.capture(1);console.log('capture',status,log.join(' '))
 log=[];let handled=await new Promise(r=>global.direct({action:'direct',url:d.url},{tab:{},id:'test',url:'https://example.org/'},r));console.log('click',status,handled,log.join(' '))
}
for(let q of [{incognito:true},{paused:true},{state:'complete'},{byExtensionId:'x'},{totalBytes:-1},{totalBytes:1048576}])console.log('eligible',q,c.eligible({...d,...q},{...p,min:1}))
for(let site of ['example.org','EXAMPLE.ORG','https://example.org','example.org/','example.org:443'])console.log('skip entry',site,'eligible',c.eligible(d,{...p,sites:site}))
for(const result of [201,204,410]){
 log=[]
 let responses=[202,202,result]
 c.fetch=async()=>({status:responses.shift(),text:async()=>'ticket'})
 await c.capture(1)
 console.log('delayed',result,log.join(' '))
 require('assert').equal(log.join(' '),result===201?'pause cancel erase':result===204?'pause resume':'pause resume notification')
}
for(const version of ['5.1.0','5.10.0','6.0.0']){
 const elements={connection:{},mode:{},min:{},sites:{}}
 const sandbox={AbortSignal,document:{getElementById:id=>elements[id],querySelector:()=>({})},
  chrome:{storage:{local:{get:async()=>({mode:'off',min:0,sites:''})}}},
  fetch:async(url,options)=>{
   require('assert').equal(url,'http://127.0.0.1:49371/status')
   require('assert').equal(options.body,'1')
   return {ok:true,json:async()=>({protocol:1,appVersion:version})}
  }}
 vm.runInNewContext(fs.readFileSync('Browser/popup.js','utf8'),sandbox)
 await new Promise(setImmediate)
 require('assert').equal(elements.connection.textContent,'Connected to Kestrel '+version)
 console.log(elements.connection.textContent)
}
})().catch(error=>{console.error(error);process.exitCode=1})
