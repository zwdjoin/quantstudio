import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { chromium } from 'playwright-core';
import { browserExecutable } from './browser_executable.mjs';
const cwd=new URL('../',import.meta.url).pathname,server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5188','--strictPort'],{cwd,stdio:'ignore'}),browser=await chromium.launch({headless:true,executablePath:browserExecutable()}),page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];
page.on('pageerror',error=>errors.push(error.message));
const version='a'.repeat(32),ids=['INS_SYN_00000','INS_SYN_00001'];let prefs={revision:0,workspace:null},barCalls=0,search='';
const records=ids.map((instrument_id,index)=>({instrument_id,issuer_id:'ISS_SYN_'+index,exchange:'XSHG',market:'CN',asset_type:'equity',timezone:'Asia/Shanghai',listed_on:'2016-01-01',delisted_on:null,status:'LISTED',aliases:[{code:index?'600001':'600000',name:index?'合成乙股':'合成甲股',valid_from:'2016-01-01',valid_to:null}]}));
const headers={'access-control-allow-origin':'http://127.0.0.1:5188','access-control-allow-credentials':'true','access-control-allow-methods':'GET,POST,PUT,OPTIONS','access-control-allow-headers':'Content-Type,Authorization'};
await page.route('http://127.0.0.1:8785/api/v1/**',async route=>{
 const request=route.request(),url=new URL(request.url()),path=url.pathname;if(request.method()==='OPTIONS')return route.fulfill({status:200,headers});
 if(path.endsWith('/preferences')){if(request.method()==='PUT'){const body=JSON.parse(request.postData());prefs={revision:prefs.revision+1,workspace:body.workspace};return route.fulfill({json:prefs,headers})}return route.fulfill({json:prefs,headers})}
 if(path.endsWith('/master')){search=url.searchParams.get('search')||'';const rows=search?records.filter(row=>row.aliases[0].code.includes(search)||row.aliases[0].name.includes(search)):records;return route.fulfill({json:{version,rows,total_count:rows.length,has_more:false,completeness:'COMPLETE'},headers})}
 if(path.endsWith('/bars')){barCalls++;const body=JSON.parse(request.postData());if(body.instrument_id===ids[1])return route.fulfill({status:503,json:{code:'SAMPLE_UNAVAILABLE'},headers});const dates=[body.start,body.end].filter((date,index,array)=>index===0||date!==array[0]);const rows=dates.map((trade_date,index)=>({instrument_id:body.instrument_id,period:'1d',trade_date,open:index?'11':'10',high:'12',low:'9',close:index?'11':'10',volume:'100',turnover:'1000',status:'TRADING',source:'synthetic-m11',currency:'CNY',quality:'VALID',event_time:trade_date+'T07:00:00Z',available_at:'2024-01-10T00:00:00Z',revision:1}));return route.fulfill({json:{version,source:'synthetic-m11',quality:'VALIDATED_SYNTHETIC',synthetic:true,as_of:body.as_of,price_view:body.price_view,rows,returned_count:rows.length,completeness:'COMPLETE'},headers})}
 if(path.endsWith('/data-operations'))return route.fulfill({json:{enabled:true,tasks:[{task_id:'task-fixture',state:'queued'}],assets:{datasets:[{version:'b'.repeat(64),quality:{status:'VALIDATED_SYNTHETIC'}}]},scheduling:{workers:[{recent:true}]}},headers});
 if(path.endsWith('/calendar'))return route.fulfill({json:{version,sessions:{}},headers});
 return route.fulfill({status:404,json:{detail:'NOT_FOUND'},headers});
});
try{
 await new Promise(resolve=>setTimeout(resolve,500));
 await page.goto('http://127.0.0.1:5188',{waitUntil:'domcontentloaded'});
 await page.getByLabel('业务数据模式').selectOption('api');
 await page.getByRole('heading',{name:'版本化市场快照'}).waitFor();
 await page.getByText(/按最多 20 条当前版本证券样本/).waitFor();
 await page.getByText(/行情数据接收/).waitFor();
 await page.getByText('Worker 在线',{exact:true}).waitFor(); await page.getByText(/任务 1 · 活动 1 · 失败 0/).waitFor();
 assert.ok(barCalls>=2,'Dashboard should load bars from API for bounded master sample');
 await page.getByText('行情失败样本 1').waitFor();
 await page.getByText('行情读取失败').waitFor();
 assert.equal(await page.getByRole('heading',{name:'市场涨跌分布'}).count(),0,'API Dashboard must not show Demo breadth');
 assert.equal(await page.getByRole('button',{name:'API 通知不可用'}).isDisabled(),true);
 await page.getByRole('textbox',{name:'Dashboard 证券搜索'}).fill('600000');
 await page.getByText(/600000 · 合成甲股/).first().waitFor();
 await page.getByRole('button',{name:'加入自选'}).click();
 await page.getByRole('textbox',{name:'Dashboard 证券搜索'}).fill(''); await page.getByRole('region',{name:'API 市场总览'}).getByRole('heading',{name:/我的关注/}).waitFor();
 await page.getByRole('button',{name:'600000 · 合成甲股'}).waitFor();
 const shell=page.getByTestId('workspace-shell');
 const dashboardPit=await shell.getAttribute('data-as-of');
 assert.match(dashboardPit,/T\d{2}:\d{2}:\d{2}/);
 await page.getByRole('region',{name:'API 市场总览'}).getByRole('button',{name:'600000 · 合成甲股'}).click();
 await page.waitForFunction(expected=>document.querySelector('[data-testid="workspace-shell"]')?.getAttribute('data-as-of')===expected,dashboardPit);
 assert.equal(await shell.getAttribute('data-instrument-id'),ids[0]);
 assert.deepEqual(errors,[]);
 console.log('API Dashboard: versioned security search, bounded market sample, saved watchlist and Demo-card isolation: PASS (synthetic fixtures)');
}finally{await browser.close();server.kill('SIGTERM')}
