import {chromium} from 'playwright-core';
import {spawn} from 'node:child_process';
import {writeFile} from 'node:fs/promises';
const procs=[]; let browser;
try {
 procs.push(spawn('.venv/bin/python',['server.py','8765'],{cwd:import.meta.dirname,stdio:'ignore'}));
 procs.push(spawn('node',['node_modules/vite/bin/vite.js','--host','127.0.0.1'],{cwd:import.meta.dirname,stdio:'ignore'}));
 for(let i=0;i<100;i++){try{if((await fetch('http://127.0.0.1:5173')).ok)break}catch{} await new Promise(r=>setTimeout(r,100));}
 browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true});
 const page=await browser.newPage(); const errors=[];page.on('pageerror',e=>errors.push(String(e)));
 await page.goto('http://127.0.0.1:5173'); await page.getByRole('button',{name:'连接独立 Python 后台'}).click(); await page.getByText('"schema_version":1',{exact:false}).waitFor();
 await page.getByRole('button',{name:'放大 K 线'}).click();
 await page.getByRole('button',{name:'运行浏览器基准'}).click();
 await page.waitForFunction(()=>document.querySelector('#results').textContent.startsWith('{'));
 const result=JSON.parse(await page.locator('#results').textContent());
 await page.locator('[tabindex="0"]').focus(); await page.keyboard.press('ArrowDown');
 const client=await page.context().newCDPSession(page);await client.send('Performance.enable');const metrics=await client.send('Performance.getMetrics');
 const output={test:'POC-01/04-headless-chrome',status:errors.length===0&&result.sortP95Ms<=1000?'PASS':'FAIL',api:'React fetch → Vite loopback proxy → independent Python: schema_version=1',actual:result,errors,cdpMetrics:metrics,expected:'API schema=1; sort P95<=1000ms; FPS60 is observational target',limits:'headless Chrome; frame timings include JS scheduling; JS heap is not total process RSS; no WebView/multiwindow'};
 await page.screenshot({path:import.meta.dirname+'/frontend.png'}); await writeFile(import.meta.dirname+'/FRONTEND_RESULTS.json',JSON.stringify(output,null,2)); console.log(JSON.stringify(output));
 if(output.status==='FAIL')process.exitCode=1;
}finally{await browser?.close();for(const p of procs)p.kill();}
