import {chromium} from 'playwright-core';
import {browserExecutable} from './browser_executable.mjs';
import {spawn} from 'node:child_process';
import {createServer} from 'node:net';
import {randomBytes} from 'node:crypto';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {setTimeout as delay} from 'node:timers/promises';
import assert from 'node:assert/strict';

const root=resolve(fileURLToPath(new URL('../../..',import.meta.url)));
const temp=await mkdtemp(join(tmpdir(),'qs-experimental-test-'));
async function unusedPort(){return await new Promise((resolve,reject)=>{const server=createServer();server.once('error',reject);server.listen(0,'127.0.0.1',()=>{const address=server.address();server.close(error=>error?reject(error):resolve(address.port))})})}
const apiPort=Number(process.env.EXPERIMENTAL_API_PORT||await unusedPort()),webPort=Number(process.env.EXPERIMENTAL_WEB_PORT||await unusedPort());
const api='http://127.0.0.1:'+apiPort,web='http://127.0.0.1:'+webPort;
const code=randomBytes(32).toString('hex');
const env={...process.env,PFRT_NATIVE_TOKEN:randomBytes(32).toString('hex'),PFRT_WEB_ENROLLMENT:code,
  VITE_PFRT_API_PORT:String(apiPort)};
const children=[];
function start(cmd,args,cwd){const c=spawn(cmd,args,{cwd,env,stdio:'ignore'});children.push(c);return c}
async function wait(url,child){for(let i=0;i<200;i++){if(child.exitCode!==null)throw Error('Process exited');try{await fetch(url);return}catch{}await delay(100)}throw Error('Startup timeout')}
let browser;
try{
 const server=start(process.env.PFRT_PYTHON||'python3',[join(root,'backend/tests/center/serve_experimental_fixture.py'),
   '--root',temp,'--port',String(apiPort),'--web-port',String(webPort)],root);
 const vite=start(process.execPath,[join(root,'apps/web/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port',String(webPort),'--strictPort'],join(root,'apps/web'));
 await wait(api+'/api/v1/experimental/versions',server);await wait(web,vite);
 browser=await chromium.launch({headless:true,executablePath:browserExecutable(),args:['--no-sandbox']});
 const context=await browser.newContext();
 assert.equal((await context.request.get(api+'/api/v1/data-operations',{headers:{Origin:web}})).status(),401);
 assert.equal((await context.request.post(api+'/session',{headers:{Origin:web},data:{enrollment_code:code}})).status(),200);
 const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(String(e)));
 await page.goto(web);await page.getByRole('button',{name:'真实行情',exact:false}).first().click();
 await page.getByLabel('真实实验日 K 线').waitFor();
 const versions=page.getByLabel('真实数据版本');
 const opts=await versions.locator('option').evaluateAll(xs=>xs.map(x=>x.value));assert.equal(opts.length,2);
 await versions.selectOption(opts[1]);await page.getByLabel('真实实验日 K 线').waitFor();
 await versions.selectOption(opts[0]);await page.getByLabel('真实实验成交额').waitFor();
 const securities=page.getByLabel('真实证券',{exact:true});
 const symbols=await securities.locator('option').evaluateAll(xs=>xs.map(x=>x.value));assert.equal(symbols.length,5);
 for(const symbol of symbols){
   if(await securities.inputValue()!==symbol){
     const response=page.waitForResponse(r=>r.url().includes('/experimental/bars?')&&r.url().includes('symbol='+symbol));
     await securities.selectOption(symbol);const bars=await (await response).json();
     assert.ok(bars.rows.length);assert.ok(bars.rows.every(r=>r.symbol===symbol.slice(2)));
   }
   await page.getByLabel('真实实验日 K 线').waitFor();
   await page.getByRole('button',{name:'加入自选'}).click();
 }
 await page.getByRole('button',{name:'自选',exact:true}).click();
 assert.equal(await securities.locator('option').count(),5);
 await page.getByText('数据证据与标准化工作台').click();
 await page.getByRole('button',{name:'数据授权中心'}).waitFor();
 await page.getByRole('button',{name:'TDX 格式与字段规范中心'}).click();
 await page.getByText('标准字段字典').waitFor();
 await page.getByRole('button',{name:'交易日历中心'}).click();
 await page.getByText('日历覆盖与缺失日期').waitFor();
 await page.getByText('交易所年度休市计划').waitFor();
 await page.getByText('计划开市不代表实际成交', {exact:false}).waitFor();
 await page.getByRole('link',{name:'交易所公告'}).waitFor();
 await page.getByRole('button',{name:'公司行为与复权证据中心'}).click();
 await page.getByText('公司行为时间线').waitFor();
 await page.getByRole('button',{name:'证券历史验证'}).click();
 await page.getByLabel('依赖字段').fill('open,close');
 const history=page.waitForResponse(r=>r.url().includes('/experimental/security-history?'));
 await page.getByRole('button',{name:'验证历史范围'}).click();
 const review=await (await history).json();
 assert.equal(review.review.status,'BLOCKED');
 assert.equal(review.review.backtest_execution_allowed,false);
 await page.getByText('范围结论 BLOCKED', {exact:false}).waitFor();
 await page.getByRole('button',{name:'研究范围工作台'}).click();
 const evaluated=page.waitForResponse(r=>r.url().includes('/research-scopes/evaluate'));
 await page.getByRole('button',{name:'评估研究范围'}).click();
 const scopeReport=await (await evaluated).json();
 assert.equal(scopeReport.report.status,'BLOCKED');
 await page.getByText('准入结论 BLOCKED').waitFor();
 const saved=page.waitForResponse(r=>r.url().includes('/research-scopes/evaluate'));
 await page.getByRole('button',{name:'保存研究快照'}).click();
 const firstSnapshot=(await (await saved).json()).snapshot.snapshot_id;
 await page.getByRole('region',{name:'历史研究回测'}).getByText('请先保存 PASS 研究范围快照。').waitFor();
 assert.equal(await page.getByRole('button',{name:'执行并保存研究结果'}).isDisabled(),true);
 const again=page.waitForResponse(r=>r.url().includes('/research-scopes/evaluate'));
 await page.getByRole('button',{name:'使用当前数据版本重新验证并创建快照'}).click();
 const nextSnapshot=(await (await again).json()).snapshot;
 assert.equal(nextSnapshot.previous,firstSnapshot);
 await page.getByRole('button',{name:'查看证券证据'}).first().click();
 await page.getByLabel('证券代码',{exact:true}).waitFor();
 await page.getByRole('button',{name:'研究范围工作台'}).click();
 await page.getByRole('button',{name:'PIT 与质量重放'}).click();
 await page.getByLabel('决策时刻（含时区）').fill('2025-01-03T00:00:00Z');
 await page.getByLabel('业务日期').fill('2025-01-02');
 await page.getByLabel('历史标的池 ID').fill('test');
 await page.getByRole('button',{name:'重放历史版本'}).click();
 await page.getByRole('alert').filter({hasText:'重放不可用'}).waitFor();
 await page.getByText('数据证据与标准化工作台').click();
 await page.getByText('字段证据与 Standard 准入评估').click();
 await page.getByLabel('证券独立版本').selectOption(opts[1]);
 await page.getByLabel('真实实验成交额').waitFor();
 await page.getByLabel('MA5 / MA10 / MA20').uncheck();await page.getByLabel('MA5 / MA10 / MA20').check();
 await page.getByText('版本质量与来源').click();
 await page.getByLabel('业务数据模式').selectOption('api');
 await page.getByRole('navigation',{name:'业务导航'}).getByRole('button',{name:/数据中心/}).click();
 const operations=page.getByRole('region',{name:'数据运营'});
 await operations.getByText('tdx-local',{exact:false}).first().waitFor();
 const synced=page.waitForResponse(r=>r.url().endsWith('/data-operations/tasks')&&r.request().method()==='POST');
 await operations.getByRole('button',{name:'增量更新'}).click();
 assert.equal((await synced).status(),200);
 await operations.getByText('OPS_SYNC',{exact:false}).waitFor();
 const schedule=page.waitForResponse(r=>r.url().endsWith('/data-operations/schedule'));
 await operations.getByRole('button',{name:'启用每日增量'}).click();
 assert.equal((await schedule).status(),200);
 await operations.getByRole('button',{name:'查看脱敏结构'}).click();
 await operations.getByText('INSPECTED',{exact:false}).waitFor();
 await page.getByLabel('业务数据模式').selectOption('demo');
 await page.getByRole('navigation',{name:'业务导航'}).getByRole('button',{name:/策略实验室/}).click();
 const factors=page.getByRole('region',{name:'因子研究'});
 const defined=page.waitForResponse(r=>r.url().endsWith('/factor-research/evaluate'));
 await factors.getByRole('button',{name:'计算或验证定义'}).click();
 assert.equal((await defined).status(),200);
 await factors.getByRole('button',{name:'生成合成因子分析输入'}).click();
 const analyzed=page.waitForResponse(r=>r.url().endsWith('/factor-research/evaluate'));
 await factors.getByRole('button',{name:'计算或验证定义'}).click();
 assert.equal((await analyzed).status(),200);
 assert.deepEqual(errors,[]);
 console.log('Experimental HTTP browser regression passed');
}finally{
 if(browser)await browser.close();
 for(const child of children)child.kill('SIGTERM');
 await delay(500);for(const child of children)if(child.exitCode===null)child.kill('SIGKILL');
 await rm(temp,{recursive:true,force:true});
}
