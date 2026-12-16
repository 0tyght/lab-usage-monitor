// Use the local, SSH-verified server certificate saved by verify.py --certificate.
const { chromium } = require('playwright-core');
const { readFileSync } = require('node:fs');
const { createHash, X509Certificate } = require('node:crypto');
const { execFileSync } = require('node:child_process');
const assert = require('node:assert/strict');
const cert = new X509Certificate(readFileSync('storage/lums-campus.crt'));
const ip = cert.subjectAltName.match(/IP Address:(10\.\d+\.\d+\.\d+)/)[1];
const base = 'https://'+ip+':8086';
const key = createHash('sha256').update(cert.publicKey.export({type:'spki',format:'der'})).digest('base64');
const old = 'https://0tyght.github.io/lab-usage-monitor/';
const forwarded = process.argv.includes('--old-qr');
const localStyle = process.argv.includes('--preview-css');
if (localStyle)console.log('PREVIEW: replacing only app.css in this browser');
// Only the two link locators enter memory. No database copy on Windows disk.
const php = `<?php
foreach(['','-wal','-shm'] as $s)if(is_file('/source/lums.sqlite'.$s))copy('/source/lums.sqlite'.$s,'/tmp/qa'.$s);
$db=new PDO('sqlite:/tmp/qa');
echo json_encode([$db->query("SELECT qr_token FROM rooms ORDER BY id LIMIT 1")->fetchColumn(),
$db->query("SELECT qr_token FROM class_sessions ORDER BY id LIMIT 1")->fetchColumn()]);`;
const tokens = JSON.parse(execFileSync('docker',['run','--rm','-i','--network','none','--tmpfs','/tmp:rw,size=32m',
  '--mount','type=volume,source=lums-online_online_storage,target=/source,readonly','--entrypoint','php','lums-app:online'],
  {input:php,windowsHide:true,encoding:'utf8'}));
async function run(){
  const overflows=[];
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--ignore-certificate-errors-spki-list='+key]});
  try {
    for(const [width,height] of [[390,844],[768,1024],[1440,900]]){
      if(forwarded){
        // Never put a real locator on the public origin, even when testing old links.
        const probe=await browser.newPage({viewport:{width,height}});
        const fake='a'.repeat(32);
        await probe.route('**/*',route=>{
          const dest=new URL(route.request().url());
          if(dest.origin===base)return route.fulfill({contentType:'text/html',body:'<main id="lan">LAN</main>'});
          if(dest.href.startsWith(old))return route.continue();
          return route.abort();
        });
        for(const query of ['', '?page=room-checkin&token=room-'+fake,'?page=student-checkin&token='+fake]){
          await probe.goto(old+query,{waitUntil:'commit',timeout:20000});
          await probe.locator('#lan').waitFor({timeout:15000});
          assert.equal(probe.url(),base+'/'+query);
        }
        await probe.close();
      }
      const page=await browser.newPage({viewport:{width,height}});
      const failures=[];
      page.on('pageerror',e=>failures.push(e.name));
      await page.route('**/*',route=>{
        const dest=new URL(route.request().url());
        if(localStyle && dest.origin===base && dest.pathname==='/assets/app.css'){
          return route.fulfill({contentType:'text/css',body:readFileSync('assets/app.css')});
        }
        if(dest.origin===base)return route.continue();
        return route.abort();
      });
      for(const [label,query,selector] of [
        ['login','','input[name="password"]'],
        ['room','?page=room-checkin&token='+tokens[0],'.room-flow__header'],
        ['class','?page=student-checkin&token='+tokens[1],'#attendance-title']
      ]){
        await page.goto(base+'/'+query,{waitUntil:'commit',timeout:20000});
        await page.locator(selector).first().waitFor({timeout:18000});
        assert.ok(page.url()===base+'/'+query || (label==='login' && page.url().startsWith(base+'/?page=login')));
        await page.evaluate(()=>document.fonts.ready);
        const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
        console.log(width,label,'rendered','horizontal overflow',overflow);
        if(overflow>1)overflows.push({width,label,overflow});
        if(label==='login')await page.screenshot({path:'storage/'+(localStyle?'preview':'lan')+'-login-'+width+'.png'});
      }
      assert.equal(failures.length,0);
      await page.close();
    }
    assert.deepEqual(overflows,[]);
    console.log(localStyle?'Local CSS preview PASS':forwarded?'Legacy gateway PASS':'LAN browser PASS');
  } finally {await browser.close();}
}
run().catch(err=>{console.error(err.name,err.message.replace(/[a-f0-9]{32}/gi,'[redacted]').slice(0,180));process.exitCode=1});
