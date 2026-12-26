import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { browserExecutable } from './browser_executable.mjs';

const require=createRequire(import.meta.url);
const {chromium}=require('playwright-core');
const root=resolve(fileURLToPath(new URL('../../../',import.meta.url)));
const rawRoot=process.env.QS_LOCAL_TDX_RAW_ROOT;
const sourceRoot=process.env.QS_LOCAL_TDX_SOURCE_ROOT;
const version=process.env.QS_LOCAL_TDX_RAW_VERSION;
if(!rawRoot||!sourceRoot||!version)throw new Error('Set QS_LOCAL_TDX_RAW_ROOT, QS_LOCAL_TDX_SOURCE_ROOT and QS_LOCAL_TDX_RAW_VERSION for an authorized local data test.');
const webPort=Number(process.env.QS_LOCAL_TDX_WEB_PORT||5184);
const apiPort=Number(process.env.QS_LOCAL_TDX_API_PORT||8785);
const webUrl=`http://127.0.0.1:${webPort}/`;
const apiUrl=`http://127.0.0.1:${apiPort}`;
const temp=await mkdtemp(join(tmpdir(),'qs-local-raw-browser-'));
const python=process.env.PYTHON||'python3';
const pythonCode=`
import sys,uvicorn
from pathlib import Path
sys.path.insert(0,${JSON.stringify(resolve(root,'fixtures/financial_golden'))})
sys.path.insert(0,${JSON.stringify(resolve(root,'backend/src'))})
from center_fixture import fixture
from pfrt.datasets.center import Center
from pfrt.market.api import create_market_app
base=Path(${JSON.stringify(temp)})
center=Center(base/'center')
version=center.publish_request(fixture(),'synthetic-browser-fixture')
app=create_market_app(base/'center',version,base/'prefs.sqlite','n'*32,'w'*32,port=${apiPort},local_day_root=Path(${JSON.stringify(rawRoot)}),local_day_source=Path(${JSON.stringify(sourceRoot)}),web_origin='http://127.0.0.1:${webPort}')
uvicorn.run(app,host='127.0.0.1',port=${apiPort},access_log=False,log_level='error')
`;
const api=spawn(python,['-c',pythonCode],{cwd:root,env:{...process.env},stdio:['ignore','pipe','pipe']});
let apiOutput='';api.stdout.on('data',x=>apiOutput+=x);api.stderr.on('data',x=>apiOutput+=x);
const vite=spawn('npm',['run','preview','--prefix','apps/web','--','--host','127.0.0.1','--port',String(webPort),'--strictPort'],{cwd:root,env:{...process.env,VITE_PFRT_API_PORT:String(apiPort)},stdio:['ignore','pipe','pipe']});
let viteOutput='';vite.stdout.on('data',x=>viteOutput+=x);vite.stderr.on('data',x=>viteOutput+=x);
let browser;
async function waitFor(url,child,label){for(let i=0;i<200;i++){if(child.exitCode!==null)throw new Error(`${label} exited: ${child.exitCode}; output=${label==='API'?apiOutput:viteOutput}`);try{const response=await fetch(url);if(response.status>=200)return}catch{}await delay(100)}throw new Error(`${label} startup timeout`)}
try{
  await Promise.all([waitFor(`${apiUrl}/api/v1/local-day` ,api,'API'),waitFor(webUrl,vite,'Web')]);
  browser=await chromium.launch({headless:true,executablePath:browserExecutable(),args:['--no-sandbox']});
  const page=await browser.newPage();
  await page.goto(webUrl);
  const pair=await page.evaluate(async(apiUrl)=>{
    const response=await fetch(apiUrl+'/session',{method:'POST',credentials:'include',headers:{'Content-Type':'application/json'},body:JSON.stringify({enrollment_code:'w'.repeat(32)})});
    return response.status;
  },apiUrl);
  assert.equal(pair,200,'web session pairing failed');
  await page.getByLabel('API 集成工作区').selectOption('数据中心API');
  const raw=page.getByLabel('本机原始日线');
  await raw.waitFor();
  await raw.getByText('读取原始目录').click();
  await raw.getByText(new RegExp(version)).first().waitFor();
  await raw.getByLabel('市场与代码').fill('sh600000');
  await raw.getByLabel('Raw 查询起始日期').fill('1999-11-10');
  await raw.getByLabel('Raw 查询结束日期').fill('2026-12-18');
  await raw.getByRole('button',{name:'查询 Raw 版本'}).click();
  await raw.getByText(/6452 条符合范围的 Raw 记录/).waitFor();
  await raw.getByText('UNCHECKED_UNITS').first().waitFor();
  assert.equal(await raw.locator('table tbody tr').count(),500);
  console.log('PASS: authenticated browser displayed 500 paged rows from the imported real Raw version; full history count matched; units remained UNKNOWN.');
} finally {
  if(browser)await browser.close();
  vite.kill('SIGTERM');api.kill('SIGTERM');
  await delay(250);await rm(temp,{recursive:true,force:true});
}
