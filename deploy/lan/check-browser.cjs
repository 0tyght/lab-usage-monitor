// Called by inventory.py --browser only. Never log QR tokens.
const { chromium } = require('playwright-core');
const { readFileSync } = require('node:fs');
const { createHash, X509Certificate } = require('node:crypto');
const assert = require('node:assert/strict');
const { base, pem, tokens } = JSON.parse(readFileSync(0,'utf8'));
const cert = new X509Certificate(pem);
const key = createHash('sha256').update(cert.publicKey.export({type:'spki',format:'der'})).digest('base64');
async function run(){
  const overflows=[];
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--ignore-certificate-errors-spki-list='+key]});
  try {
    for(const [width,height] of [[390,844],[768,1024],[1440,900]]){
      const page=await browser.newPage({viewport:{width,height}});
      const failures=[];
      page.on('pageerror',e=>failures.push(e.name));
      await page.route('**/*',route=>{
        const dest=new URL(route.request().url());
        if(dest.origin===base)return route.continue();
        return route.abort();
      });
      for(const [label,query,selector] of [
        ['login','','input[name="password"]'],
        ['room','?page=room-checkin&token='+tokens[0],'.room-flow__header'],
        ['class','?page=student-checkin&token='+tokens[1],'#attendance-title']
      ]){
        if(query.endsWith("=null")){console.log(label,"skipped: empty");continue;}
        await page.goto(base+'/'+query,{waitUntil:'commit',timeout:20000});
        await page.locator(selector).first().waitFor({timeout:18000});
        assert.ok(page.url()===base+'/'+query || (label==='login' && page.url().startsWith(base+'/?page=login')));
        await page.evaluate(()=>document.fonts.ready);
        const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
        console.log(width,label,'rendered','horizontal overflow',overflow);
        if(overflow>1)overflows.push({width,label,overflow});
      }
      assert.equal(failures.length,0);
      await page.close();
    }
    assert.deepEqual(overflows,[]);
    console.log('Campus layout only, pinned server key');
  } finally {await browser.close();}
}
run().catch(err=>{console.error(err.name,err.message.replace(/[a-f0-9]{32}/gi,'[redacted]').slice(0,180));process.exitCode=1});
