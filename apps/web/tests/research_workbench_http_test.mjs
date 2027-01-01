import { browserExecutable } from './browser_executable.mjs';
import assert from 'node:assert/strict';
import { mkdir, mkdtemp, rm } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { setTimeout as delay } from 'node:timers/promises';
import { createRequire } from 'node:module';
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright-core');
const webRoot = resolve(fileURLToPath(new URL('..', import.meta.url)));
const projectRoot = resolve(webRoot, '../..');
await mkdir(join(projectRoot, 'work'), { recursive: true });
const root = await mkdtemp(join(projectRoot, 'work', 'research-http-'));
const token = 'research-http-native-' + 'n'.repeat(32);
const code = 'research-http-pair-' + 'w'.repeat(32);
const webOrigin = 'http://127.0.0.1:5184';
const browserPath = browserExecutable();
const python = process.env.PFRT_PYTHON || 'python3';
let api, web, browser;
function start(command, args, cwd, env) {
  const child = spawn(command, args, { cwd, env, detached: process.platform !== 'win32', stdio: ['ignore', 'pipe', 'pipe'] });
  child.output = ''; child.stdout.on('data', x => { child.output += x.toString(); }); child.stderr.on('data', x => { child.output += x.toString(); }); return child;
}
async function stop(child) {
  if (!child) return;
  if (process.platform === 'win32') { if (child.exitCode === null) child.kill('SIGTERM'); } else { try { process.kill(-child.pid, 'SIGTERM'); } catch {} }
  if (child.exitCode === null) await Promise.race([new Promise(resolve => child.once('close', resolve)), delay(2000)]);
  if (process.platform === 'win32') { if (child.exitCode === null) child.kill('SIGKILL'); } else { try { process.kill(-child.pid, 'SIGKILL'); } catch {} }
}
async function wait(url, status, child) {
  for (let i=0;i<160;i++) { if (child?.exitCode !== null && child?.exitCode !== undefined) throw Error(child.output); try { const r=await fetch(url,{headers:{Origin:'tauri://localhost'}}); if (r.status===status) return; } catch {} await delay(75); }
  throw Error(`not ready: ${url}\n${child?.output||''}`);
}
async function startApi() {
  api=start(python,['-m','pfrt.market.serve','--root',root,'--port','8785'],projectRoot,{...process.env,PYTHONPATH:resolve(projectRoot,'backend/src'),PFRT_NATIVE_TOKEN:token,PFRT_WEB_ENROLLMENT:code});
  await wait('http://127.0.0.1:8785/api/v1/preferences',401,api);
}
try {
  await new Promise((done,reject)=>{const seed=spawn(python,[resolve(projectRoot,'backend/tests/market/prepare_import_http_fixture.py'),root,join(root,'selected.json')],{cwd:projectRoot,env:{...process.env,PYTHONPATH:resolve(projectRoot,'backend/src')},stdio:'inherit'});seed.once('error',reject);seed.once('close',code=>code===0?done():reject(Error(`seed exit ${code}`)));});
  await startApi();
  const clientCode="import os; from pfrt.research import ResearchClient; c=ResearchClient(os.environ['PFRT_NATIVE_TOKEN']); v=c.versions()[0]['version']; q=c.query(v,'market_bar','2025-01-01T00:00:00Z',['INS_SYN_00000'],'2024-01-08','2024-01-08',10); assert q['rows'][0]['close']=='14'; s=c.screen({'version':v,'as_of':'2025-01-01T00:00:00Z','effective_on':'2024-01-08','combine':'AND','conditions':[{'field':'close','operator':'gt','value':'15'}]}); assert [r['instrument_id'] for r in s['rows']]==['INS_SYN_00002']; print('PASS: Python read-only client over real authenticated HTTP and PIT screen reference')";
  const clientResult=spawnSync(python,['-c',clientCode],{cwd:projectRoot,env:{...process.env,PYTHONPATH:resolve(projectRoot,'backend/src'),PFRT_NATIVE_TOKEN:token},encoding:'utf8'});
  assert.equal(clientResult.status,0,clientResult.stderr||clientResult.stdout); assert.match(clientResult.stdout,/PASS: Python read-only client/);
  web=start('npm',['run','dev','--','--host','127.0.0.1','--port','5184','--strictPort'],webRoot,process.env);
  await wait(webOrigin,200,web);
  browser=await chromium.launch({headless:true,executablePath:browserPath,args:['--no-sandbox']});
  const page=await browser.newPage(); await page.goto(webOrigin);
  await page.getByLabel('API 集成工作区').selectOption('标的池/筛选');
  await page.getByLabel('本地配对码').fill(code); await page.getByRole('button',{name:'本地授权'}).click(); await page.getByText('● 已连接',{exact:false}).waitFor();
  await page.getByText('INS_SYN_00000',{exact:false}).first().waitFor();
  await page.getByLabel('标的池日期').fill('2024-01-08');
  await page.getByLabel('筛选名称').fill('HTTP 合成筛选'); await page.getByRole('button',{name:'运行筛选'}).click();
  await page.waitForFunction(()=>document.querySelector('.indicator-panel')?.innerText.includes('2 项'));
  const screenText=await page.locator('.indicator-panel').innerText();
  assert.match(screenText,/2 项/,screenText);
  await page.getByRole('button',{name:'加入自选'}).first().click();
  await page.getByRole('button',{name:'保存工作空间'}).click();
  await page.getByRole('button',{name:'保存条件'}).click();
  await page.getByLabel('已保存筛选条件').selectOption({label:'HTTP 合成筛选 · r1'});
  await page.getByLabel('条件 1').selectOption({label:'MA(3)收盘价'});
  await page.getByLabel('阈值').first().fill('14');
  await page.getByRole('button',{name:'运行筛选'}).click();
  await page.waitForFunction(()=>document.querySelector('.indicator-panel')?.innerText.includes('1 项'));
  assert.match(await page.locator('.indicator-panel').innerText(),/INS_SYN_00002/);
  await page.getByLabel('阈值').first().fill('15');
  assert.equal(await page.getByRole('button',{name:'加入自选'}).isDisabled(),true);
  assert.match(await page.locator('.indicator-panel').innerText(),/条件已变更/);
  await page.getByLabel('阈值').first().fill('14'); await page.getByRole('button',{name:'运行筛选'}).click();
  await page.waitForFunction(()=>document.querySelector('.indicator-panel')?.innerText.includes('1 项'));
  await page.getByRole('button',{name:'保存研究快照'}).click();
  await page.getByText('研究快照已保存',{exact:true}).waitFor();
  await page.getByRole('button',{name:'复现研究运行'}).click();
  await page.getByText('历史研究已复现，结果一致',{exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'加入自选'}).first().isDisabled(),false);
  await page.getByLabel('API 集成工作区').selectOption('指标');
  await page.getByLabel('公式名称').fill('HTTP MA 三'); await page.getByRole('button',{name:'保存公式'}).click();
  await page.getByRole('button',{name:'应用到行情图表'}).click();
  await page.getByLabel('API 集成工作区').selectOption('行情');
  await page.getByLabel('指标图例').getByText('MA(C,3)',{exact:false}).waitFor();
  await page.getByLabel('API 集成工作区').selectOption('量化研究');
  await page.getByRole('button',{name:'运行日线回测'}).click();
  await page.getByRole('alert').getByText(/BACKTEST_CORPORATE_ACTION_UNSUPPORTED/).waitFor();
  assert.equal(await page.locator('.workspace-shell').getAttribute('data-instrument-id'),'INS_SYN_00000','backtest must keep the selected Research security and surface engine limitations');
  await page.getByLabel('回测标的').fill('INS_SYN_00001');
  await page.getByRole('button',{name:'运行日线回测'}).click();
  await page.getByText('期末权益 1019 CNY',{exact:false}).waitFor();
  await page.waitForFunction(()=>document.querySelector('.workspace-shell')?.getAttribute('data-instrument-id')==='INS_SYN_00001');
  await page.getByRole('button',{name:'复现回测'}).click();
  await page.getByText('复现完成，账本结果一致',{exact:true}).waitFor();
  const headers={Origin:'tauri://localhost',Authorization:`Bearer ${token}`};
  let screens=await fetch('http://127.0.0.1:8785/api/v1/screens',{headers}).then(r=>r.json());
  let formulas=await fetch('http://127.0.0.1:8785/api/v1/formulas',{headers}).then(r=>r.json());
  let runs=await fetch('http://127.0.0.1:8785/api/v1/research-runs',{headers}).then(r=>r.json());
  let backtests=await fetch('http://127.0.0.1:8785/api/v1/backtest-runs',{headers}).then(r=>r.json());
  assert.equal(backtests.count,2);
  const btOriginal=backtests.runs.find(x=>!x.replay_of); const btDetail=await fetch(`http://127.0.0.1:8785/api/v1/backtest-runs/${btOriginal.id}`,{headers}).then(r=>r.json()); assert.equal(btDetail.result.equity,'1019');
  assert.equal(screens.screens[0].name,'HTTP 合成筛选'); assert.equal(formulas.formulas[0].name,'HTTP MA 三'); assert.equal(runs.count,2); assert.ok(runs.runs.some(x=>x.replay_of));
  const prefs=await fetch('http://127.0.0.1:8785/api/v1/preferences',{headers}).then(r=>r.json());
  assert.deepEqual(prefs.workspace.groups['我的自选'],['INS_SYN_00002']);
  await stop(api); api=null; await startApi();
  await page.reload();
  await page.getByLabel('API 集成工作区').selectOption('标的池/筛选');
  await page.getByLabel('本地配对码').waitFor();
  await page.getByLabel('本地配对码').fill(code); await page.getByRole('button',{name:'本地授权'}).click();
  await page.getByText('● 已连接',{exact:false}).waitFor();
  await page.getByLabel('API 集成工作区').selectOption('量化研究');
  screens=await fetch('http://127.0.0.1:8785/api/v1/screens',{headers}).then(r=>r.json());
  formulas=await fetch('http://127.0.0.1:8785/api/v1/formulas',{headers}).then(r=>r.json());
  runs=await fetch('http://127.0.0.1:8785/api/v1/research-runs',{headers}).then(r=>r.json());
  backtests=await fetch('http://127.0.0.1:8785/api/v1/backtest-runs',{headers}).then(r=>r.json());
  assert.equal(backtests.count,2);
  const persistedBacktest=backtests.runs.find(x=>!x.replay_of);
  const persistedDetail=await fetch(`http://127.0.0.1:8785/api/v1/backtest-runs/${persistedBacktest.id}`,{headers}).then(r=>r.json());
  assert.equal(persistedDetail.result.equity,'1019');
  await page.getByLabel('已保存日线回测').selectOption(persistedBacktest.id);
  const persistedEquityText=`期末权益 ${persistedDetail.result.equity} CNY`;
  try { await page.getByText(persistedEquityText,{exact:false}).waitFor(); }
  catch (error) {
    const dom=await page.locator('.indicator-panel').innerText().catch(()=>'<indicator panel unavailable>');
    const status=await page.getByRole('status').allInnerTexts().catch(()=>[]);
    throw new Error(`Saved backtest did not render persisted API equity after restart. Expected: ${persistedEquityText}; API: ${JSON.stringify(persistedDetail)}; status: ${JSON.stringify(status)}; DOM: ${dom}; cause: ${error}`);
  }
  await page.getByRole('button',{name:'复现回测'}).click();
  await page.getByText('复现完成，账本结果一致',{exact:true}).waitFor();
  assert.equal(screens.screens[0].name,'HTTP 合成筛选'); assert.equal(formulas.formulas[0].name,'HTTP MA 三'); assert.equal(runs.count,2);
  const original=runs.runs.find(x=>!x.replay_of); const originalDetail=await fetch(`http://127.0.0.1:8785/api/v1/research-runs/${original.id}`,{headers}).then(r=>r.json()); assert.equal(originalDetail.result.rows[0].instrument_id,'INS_SYN_00002');
  await page.getByLabel('业务数据模式').selectOption('api');
  await page.getByRole('navigation',{name:'业务导航'}).getByRole('button',{name:'研究中心'}).click();
  await page.getByTestId('subnav-research-home').click();
  await page.getByRole('heading',{name:'研究中心 · 版本化条件筛选'}).waitFor();
  const currentVersion=(await fetch('http://127.0.0.1:8785/api/v1/versions?limit=10',{headers}).then(r=>r.json())).versions[0].version;
  const chain=await page.evaluate(async version=>{
    const {createApiSecurityMasterService}=await import('/src/services/securityMaster.ts');
    const {createApiWatchlistService}=await import('/src/services/watchlist.ts');
    const {createApiMarketService}=await import('/src/services/market.ts');
    const {createApiFundamentalsService}=await import('/src/services/fundamentals.ts');
    const {createApiResearchService}=await import('/src/services/research.ts');
    const {createApiStrategyService}=await import('/src/services/strategy.ts');
    const {createDataManagementService}=await import('/src/services/dataManagement.ts');
    const {createApiQCService}=await import('/src/services/qc.ts');
    const master=createApiSecurityMasterService(), watch=createApiWatchlistService({securityMaster:master});
    const asOf='2025-01-01T00:00:00Z', on='2024-01-08';
    const found=await master.search({query:'SYN00001',on,versionId:version});
    const security=found.records.find(r=>r.instrumentId==='INS_SYN_00001');
    if(!security)throw Error('missing selected security');
    const id=security.instrumentId;
    const before=await watch.load();
    const added=await watch.add(id);
    const bars=await createApiMarketService().getBars({instrumentId:id,version,asOf,start:'2024-01-02',end:on,priceView:'raw',anchor:on,period:'1d'});
    const facts=await createApiFundamentalsService().query({instrumentId:id,version,asOf});
    const research=createApiResearchService();
    const definition={version,asOf,effectiveOn:on,priceView:'raw',anchor:on,instrumentIds:[id],combine:'AND',conditions:[{field:'close',operator:'gt',value:'0'}],sortBy:'code',descending:false};
    const saved=await research.saveScreen('系统集成筛选',definition);
    const restored=(await research.listScreens()).find(x=>x.id===saved.id);
    const run=await research.createRun('系统集成研究',definition);
    const detail=await research.getRun(run.id);
    const strategy=createApiStrategyService();
    const backtest=await strategy.run('系统集成回测',{version,instrumentId:id,start:'2024-01-02',end:on,asOf,formula:'MA(C,2)',initialCash:'1000',quantity:10,commissionPerFill:'1'});
    const replay=await strategy.replay(backtest.id);
    const data=createDataManagementService(), evidence=await createApiQCService(data).inspect(version);
    const controller=new AbortController(); controller.abort();
    let cancelled=false, invalidVersionRejected=false;
    try { await master.search({query:'SYN00001',on,versionId:version},controller.signal); } catch { cancelled=true; }
    try { await createApiFundamentalsService().query({instrumentId:id,version:'f'.repeat(32),asOf}); } catch { invalidVersionRejected=true; }
    if(!before.groups[before.group]?.includes(id))await watch.remove(id);
    return {security,masterVersion:found.version,added,bars,facts,restored,detail,backtest,replay,evidence,cancelled,invalidVersionRejected};
  },currentVersion);
  assert.equal(chain.masterVersion,currentVersion);
  assert.equal(chain.added.items.find(x=>x.instrumentId===chain.security.instrumentId)?.exchange,chain.security.exchange);
  assert.equal(chain.bars.version,currentVersion);
  assert.ok(chain.bars.bars.every(x=>x.instrumentId===chain.security.instrumentId));
  assert.equal(chain.facts.version,currentVersion);
  assert.ok(chain.facts.rows.every(x=>x.instrumentId===chain.security.instrumentId && Date.parse(x.availableAt)<=Date.parse('2025-01-01T00:00:00Z')));
  assert.equal(chain.restored.definition.version,currentVersion);
  assert.equal(chain.detail.result.rows[0].instrumentId,chain.security.instrumentId);
  assert.equal(chain.backtest.result.instrument_id,chain.security.instrumentId);
  assert.equal(chain.backtest.result.version,currentVersion);
  assert.equal(chain.replay.matches_original,true);
  assert.equal(chain.evidence.version.version,currentVersion);
  assert.equal(chain.cancelled,true);
  assert.equal(chain.invalidVersionRejected,true);
  assert.equal(chain.detail.definition.asOf,'2025-01-01T00:00:00Z');
  assert.equal(Date.parse(chain.backtest.result.as_of),Date.parse(chain.detail.definition.asOf));
  await page.getByLabel('研究数据版本').fill(currentVersion);
  await page.getByLabel('研究 PIT').waitFor();
  await page.getByLabel('研究有效日期').fill('2024-01-08');
  await page.getByLabel('研究证券范围').fill('INS_SYN_00000');
  await page.getByLabel('阈值').fill('13');
  await page.getByLabel('配置/快照名称').fill('ResearchService HTTP 合成筛选');
  await page.getByRole('button',{name:'执行筛选'}).last().click();
  await page.getByText('筛选结果 （1）').waitFor();
  assert.equal(await page.locator('.research-api-table tbody tr').count(),1);
  assert.match(await page.locator('.research-api-context').innerText(),/API.*project-test-only.*VALIDATED_SYNTHETIC.*VERSIONED_SYNTHETIC_DATASET_ONLY/);
  await page.getByRole('button',{name:'保存筛选配置'}).click();
  await page.waitForFunction(()=>Array.from(document.querySelector('[aria-label="API 研究配置恢复"]')?.options||[]).some(option=>option.text.includes('ResearchService HTTP 合成筛选'))).catch(async error=>{console.error('ResearchService save UI:',await page.locator('.research-api-workbench').innerText());console.error('ResearchService saved configs:',JSON.stringify(await fetch('http://127.0.0.1:8785/api/v1/screens',{headers}).then(r=>r.json())));throw error;});
  await page.getByRole('button',{name:'创建研究运行快照'}).click();
  await page.getByText(/运行 [0-9a-f-]+ · COMPLETED/).waitFor();
  const apiScreens=await fetch('http://127.0.0.1:8785/api/v1/screens',{headers}).then(r=>r.json());
  const apiRuns=await fetch('http://127.0.0.1:8785/api/v1/research-runs',{headers}).then(r=>r.json());
  assert.ok(apiScreens.screens.some(x=>x.name==='ResearchService HTTP 合成筛选'));
  assert.ok(apiRuns.runs.some(x=>x.name==='ResearchService HTTP 合成筛选'&&x.status==='COMPLETED'));
  await page.getByRole('navigation',{name:'业务导航'}).getByRole('button',{name:'策略实验室'}).click();
  await page.getByTestId('subnav-strategy-development').click();
  await page.getByText('● 已连接',{exact:false}).waitFor();
  await page.getByLabel('数据版本').fill(currentVersion);
  const dailyBacktest=page.getByTestId('daily-backtest-panel');
  await dailyBacktest.getByLabel('回测标的').fill('INS_SYN_00001');
  const previousBacktestId=await dailyBacktest.getByLabel('已保存日线回测').inputValue();
  const runButton=dailyBacktest.getByRole('button',{name:'运行日线回测'});
  const strategyPage=page.locator('.workspace-page-template--strategy');
  assert.equal(await strategyPage.evaluate(el=>getComputedStyle(el).overflowY),'auto','API strategy workspace must scroll instead of clipping lower business panels');
  await runButton.scrollIntoViewIfNeeded();
  assert.equal(await runButton.isEnabled(),true,`daily backtest run must be enabled; panel: ${await dailyBacktest.innerText()}`);
  const backtestRequests=[];
  const pageErrors=[];
  page.on('pageerror',error=>pageErrors.push(error.message));
  page.on('request',request=>{if(request.url().includes('/api/v1/backtest-runs'))backtestRequests.push({method:request.method(),url:request.url()})});
  await page.evaluate(()=>{window.__qsClickTrace=[];document.addEventListener('click',event=>{const target=event.target instanceof Element?event.target:null;window.__qsClickTrace.push({phase:'capture',tag:target?.tagName,text:target?.textContent?.trim().slice(0,80),testId:target?.closest('[data-testid]')?.getAttribute('data-testid')})},true);document.addEventListener('click',event=>{const target=event.target instanceof Element?event.target:null;window.__qsClickTrace.push({phase:'bubble',tag:target?.tagName,text:target?.textContent?.trim().slice(0,80),testId:target?.closest('[data-testid]')?.getAttribute('data-testid')})})});
  const runButtonDetails=await runButton.evaluate(el=>{const rect=el.getBoundingClientRect();const top=document.elementFromPoint(rect.left+rect.width/2,rect.top+rect.height/2);return {html:el.outerHTML,rect:{x:rect.x,y:rect.y,width:rect.width,height:rect.height},top:top?.outerHTML?.slice(0,300),connected:el.isConnected}});
  const createRequestPromise=page.waitForRequest(request=>{const url=new URL(request.url());return url.pathname==='/api/v1/backtest-runs'&&request.method()==='POST';},{timeout:10000});
  await runButton.click();
  let createRequest;
  try { createRequest=await createRequestPromise; }
  catch(error) {
    console.error('Daily backtest create panel:',await dailyBacktest.innerText());
    console.error('Daily backtest create state:',await dailyBacktest.evaluate(el=>({ready:el.getAttribute('data-ready'),activeVersion:el.getAttribute('data-active-version'),runId:el.getAttribute('data-run-id')})));
    console.error('Daily backtest run button enabled:',await runButton.isEnabled());
    console.error('Daily backtest alerts:',await dailyBacktest.getByRole('alert').allInnerTexts());
    console.error('Observed backtest requests:',JSON.stringify(backtestRequests));
    console.error('Run button DOM:',JSON.stringify(runButtonDetails));
    console.error('Document click trace:',JSON.stringify(await page.evaluate(()=>window.__qsClickTrace)));
    console.error('Page errors:',JSON.stringify(pageErrors));
    throw error;
  }
  const createResponse=await createRequest.response();
  assert.ok(createResponse,`daily backtest create request failed: ${createRequest.failure()?.errorText||'no response'}`);
  const createdBacktest=await createResponse.json();
  assert.equal(createResponse.status(),200,`daily backtest create response: ${JSON.stringify(createdBacktest)}`);
  assert.ok(createdBacktest.id,'daily backtest creation must return a persisted run id');
  assert.notEqual(createdBacktest.id,previousBacktestId,'the test must verify a newly created run, not reuse a stale workspace run');
  try {
    await page.waitForFunction(id=>document.querySelector('[data-testid="workspace-shell"]')?.getAttribute('data-backtest-run-id')===id,createdBacktest.id);
    await page.waitForFunction(id=>document.querySelector('select[aria-label="已保存日线回测"]')?.value===id,createdBacktest.id);
    await page.getByText(/期末权益 .* CNY/).waitFor({timeout:10000});
    const activeBacktestId=await page.getByTestId('workspace-shell').getAttribute('data-backtest-run-id');
    assert.equal(activeBacktestId,createdBacktest.id,'the newly created run must become the active workspace run');
    assert.equal(await dailyBacktest.getByLabel('已保存日线回测').inputValue(),createdBacktest.id,'the rendered backtest detail must match the new run');
    assert.equal(await dailyBacktest.getAttribute('data-run-id'),createdBacktest.id,'the daily backtest panel must render the new run');
    assert.equal(await dailyBacktest.getAttribute('data-ready'),'true','the replay panel must be connected before replay');
    assert.ok(await dailyBacktest.getAttribute('data-active-version'),'the replay panel must have an active data version');
  }
  catch (error) {
    console.error('Daily backtest panel after HTTP run:', await dailyBacktest.innerText());
    console.error('Workspace context:', await page.getByTestId('workspace-shell').evaluate(el => ({
      instrument: el.getAttribute('data-instrument-id'),
      version: el.getAttribute('data-data-version'),
      asOf: el.getAttribute('data-as-of'),
    })));
    console.error('Backtest runs API:', await fetch('http://127.0.0.1:8785/api/v1/backtest-runs', { headers }).then(response => response.text()));
    throw error;
  }
  const replaySourceId=await dailyBacktest.getByLabel('已保存日线回测').inputValue();
  assert.equal(replaySourceId,createdBacktest.id,'replay source must be the newly created daily run');
  assert.equal(await dailyBacktest.getAttribute('data-run-id'),replaySourceId,'replay source and panel run state must agree');
  const replayButton=dailyBacktest.getByRole('button',{name:'复现回测'});
  assert.equal(await replayButton.isEnabled(),true,`daily replay must be enabled before request; panel: ${await dailyBacktest.innerText()}`);
  const replayRequestPromise=page.waitForRequest(request=>{const url=new URL(request.url());return url.pathname.startsWith('/api/v1/backtest-runs/')&&url.pathname.endsWith('/replay')&&request.method()==='POST';},{timeout:10000});
  await replayButton.click();
  let replayRequest;
  try { replayRequest=await replayRequestPromise; }
  catch(error) {
    console.error('Daily backtest replay panel:',await dailyBacktest.innerText());
    console.error('Daily backtest replay button enabled:',await replayButton.isEnabled());
    console.error('Daily backtest selected run:',replaySourceId);
    console.error('Workspace context:',await page.getByTestId('workspace-shell').evaluate(el=>({instrument:el.getAttribute('data-instrument-id'),version:el.getAttribute('data-data-version'),asOf:el.getAttribute('data-as-of'),runId:el.getAttribute('data-backtest-run-id')})));
    throw error;
  }
  const replayRequestUrl=new URL(replayRequest.url());
  assert.equal(replayRequestUrl.pathname,`/api/v1/backtest-runs/${replaySourceId}/replay`,`replay request must target the selected source run, got ${replayRequestUrl.pathname}`);
  const replayResponse=await replayRequest.response();
  assert.ok(replayResponse,`daily replay request failed before receiving a response: ${replayRequest.failure()?.errorText||'unknown network failure'}`);
  const replayPayload=await replayResponse.json();
  assert.equal(replayResponse.status(),200,`daily replay endpoint response: ${JSON.stringify(replayPayload)}`);
  assert.equal(replayPayload.replay?.replay_of,replaySourceId,`daily replay must retain its source reference: ${JSON.stringify(replayPayload)}`);
  try { await dailyBacktest.getByRole('status').filter({hasText:'复现完成，账本结果一致'}).waitFor({timeout:10000}); }
  catch(error) {
    console.error('Daily backtest replay status:',await dailyBacktest.innerText());
    console.error('Persisted backtest runs:',await fetch('http://127.0.0.1:8785/api/v1/backtest-runs',{headers}).then(r=>r.text()));
    throw error;
  }
  const strategyRuns=await fetch('http://127.0.0.1:8785/api/v1/backtest-runs',{headers}).then(r=>r.json());
  assert.ok(strategyRuns.runs.length>=4);
  const dailyReplay=strategyRuns.runs.find(item=>item.replay_of===replaySourceId);
  assert.ok(dailyReplay,`daily backtest replay must be listed with its original run reference: ${JSON.stringify({replaySourceId,runs:strategyRuns.runs})}`);
  assert.equal(await dailyBacktest.getByLabel('已保存日线回测').inputValue(),dailyReplay.id,'the replay must remain selected after its outcome is rendered');
  const [backtestOriginalDetail,backtestReplayDetail]=await Promise.all([replaySourceId,dailyReplay.id].map(id=>fetch('http://127.0.0.1:8785/api/v1/backtest-runs/'+id,{headers}).then(r=>r.json())));
  assert.deepEqual(backtestReplayDetail.result,backtestOriginalDetail.result,'persisted replay result must exactly match the original result');
  await page.getByRole('navigation',{name:'业务导航'}).getByRole('button',{name:'数据中心'}).click();
  await page.getByText('质量 VALIDATED_SYNTHETIC · SYNTHETIC').waitFor();
  await page.getByRole('navigation',{name:'业务导航'}).getByRole('button',{name:'验证中心'}).click();
  await page.getByRole('button',{name:'读取版本质量元数据'}).click();
  await page.getByText('版本元数据证据').waitFor();
  assert.match(await page.locator('.qc-detail pre').innerText(),/synthetic-m11/);
  // Exercise the actual Dashboard -> Market action against the same real backend.
  await page.getByRole('navigation',{name:'业务导航'}).getByRole('button',{name:'工作台'}).click();
  await page.getByRole('region',{name:'API 市场总览'}).waitFor();
  const dashboardSearch=page.getByRole('textbox',{name:'Dashboard 证券搜索'});
  await dashboardSearch.fill('SYN00000');
  const dashboardOption=page.getByRole('listbox',{name:'证券搜索结果'}).getByRole('option').filter({hasText:'INS_SYN_00000'});
  await dashboardOption.waitFor();
  const shell=page.getByTestId('workspace-shell');
  const dashboardPit=await shell.getAttribute('data-as-of');
  assert.match(dashboardPit,/T\d{2}:\d{2}:\d{2}/);
  const handoffResponse=page.waitForResponse(r=>{
    const req=r.request();
    if(new URL(r.url()).pathname!=='/api/v1/bars'||req.method()!=='POST')return false;
    const q=req.postDataJSON();
    return q.instrument_id==='INS_SYN_00000'&&q.version===currentVersion;
  });
  await dashboardOption.getByRole('button',{name:'查看行情'}).click();
  const handoff=await handoffResponse;
  assert.equal(handoff.status(),200);
  const handoffQuery=handoff.request().postDataJSON(),handoffBody=await handoff.json();
  assert.equal(handoffQuery.as_of,dashboardPit);
  assert.equal(handoffBody.as_of,dashboardPit);
  assert.equal(handoffBody.version,currentVersion);
  assert.equal(await shell.getAttribute('data-instrument-id'),'INS_SYN_00000');
  assert.equal(await shell.getAttribute('data-as-of'),dashboardPit);
  console.log('PASS: Dashboard search to Market with real HTTP and unchanged PIT timestamp');
  console.log('PASS: synthetic-backend real HTTP pool/screen/formula/run/replay, API ResearchService browser save/snapshot against the live test server, and persistence across API restart');
} finally { if(browser) await browser.close(); await stop(web); await stop(api); await rm(root,{recursive:true,force:true}); }
