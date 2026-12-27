const {chromium}=require(process.env.KESTREL_PLAYWRIGHT||'C:/Users/shree/AppData/Roaming/npm/node_modules/@playwright/mcp/node_modules/playwright')
const fs=require('fs'),path=require('path'),assert=require('assert')
;(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'})
 try{
  for(const scheme of ['light','dark']){
   for(const width of [290,340]){
    const page=await browser.newPage({viewport:{width,height:640},colorScheme:scheme})
    await page.addInitScript(()=>{
     window.__calls=[]
     const store={mode:'ask',min:0,sites:'',outcome:'Open Kestrel and retry pending handoffs before resuming browser downloads.','handoff:7':{}}
     window.chrome={
      storage:{local:{get:async q=>typeof q==='string'?{[q]:store[q]}:q===null?{...store}:Object.fromEntries(Object.keys(q).map(k=>[k,store[k]??q[k]])),set:async()=>{}}},
      permissions:{contains:async()=>false,request:async()=>{window.__calls.push('permission');return true}},
      action:{setBadgeText:async t=>window.__calls.push('badge:'+t.text)},
      runtime:{sendMessage:async m=>{window.__calls.push('msg:'+JSON.stringify(m));return true},sendNativeMessage:async()=>({})},
      notifications:{}
     }
     window.fetch=async()=>({ok:true,json:async()=>({protocol:1,appVersion:'5.6.2'})})
    })
    await page.goto('file://'+path.resolve('Browser/popup.html'))
    await page.waitForTimeout(250)
    const info=await page.evaluate(()=>({
     overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth,
     calls:window.__calls,
     outcome:document.getElementById('outcome').textContent,
     errorClass:document.getElementById('outcome').classList.contains('error'),
     recover:document.getElementById('recover').textContent
    }))
    assert.equal(info.overflow,false,'Horizontal overflow at '+width+' '+scheme)
    assert(info.calls.includes('permission'),'Permission request must be automatic')
    assert(info.errorClass,'Error outcome must be visibly marked')
    assert(info.recover.includes('(1)'),'Pending handoffs must be counted')
    await page.locator('#recover').click()
    assert((await page.evaluate(()=>window.__calls)).includes('msg:{"reset":true}'))
    console.log('PASS popup '+scheme+' '+width+'px: no overflow, auto permission, error state, one-click reset')
    await page.close()
   }
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
