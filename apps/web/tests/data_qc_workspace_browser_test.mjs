import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { chromium } from 'playwright-core';
import { browserExecutable } from './browser_executable.mjs';
const cwd=new URL('../',import.meta.url).pathname;
const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5187','--strictPort'],{cwd,stdio:'ignore'});
const browser=await chromium.launch({headless:true,executablePath:browserExecutable()});
const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.on('pageerror',error=>errors.push(error.message));
const version='a'.repeat(32),reportId='b'.repeat(64);let failReport=false,reportCalls=0,reports=[];
const report={dataset_version:version,source:'synthetic-m11',classification:'SYNTHETIC_CENTER',calendar_version:'calendar-syn-1',calendar_status:'UNDETERMINED',coverage:null,expected:0,present:0,undetermined_days:3,suspended_days:0,not_updated_days:0,issue_counts:{MISSING_TRADING_DAY:1},checked_at:'2026-12-24T00:00:00Z',rule_version:'daily-quality-v1'};
await page.route('http://127.0.0.1:8785/api/v1/**',async route=>{
  const url=new URL(route.request().url()),path=url.pathname;
  if(path.endsWith('/versions'))return route.fulfill({json:{versions:[{version,source:'synthetic-m11',license:'project-test-only',quality_status:'VALIDATED_SYNTHETIC',synthetic:true}],returned_count:1}});
  if(path.endsWith('/data-center/calendars'))return route.fulfill({json:{items:[{calendar_id:'SSE-CN-EQUITY',version:'calendar-syn-1',market:'SSE',asset_type:'equity',start:'2024-01-01',end:'2024-12-31',evidence_status:'SYNTHETIC'},{calendar_id:'SSE-CN-EQUITY',version:'calendar-syn-2',market:'SSE',asset_type:'equity',start:'2025-01-01',end:'2025-12-31',evidence_status:'SYNTHETIC'}]}});
  if(path.endsWith('/data-center/quality/reports')&&route.request().method()==='POST'){reportCalls++;if(failReport){failReport=false;return route.fulfill({status:503,json:{detail:'QUALITY_UNAVAILABLE'}})}const request=JSON.parse(route.request().postData()||'{}');reports=[{id:reportId,checked_at:report.checked_at}];return route.fulfill({json:{id:reportId,report:{...report,calendar_version:request.calendar_version}}})}
  if(path.endsWith('/data-center/quality/reports'))return route.fulfill({json:{items:reports}});
  if(path.endsWith('/data-center/quality/reports/'+reportId))return route.fulfill({json:report});
  if(path.endsWith('/data-operations'))return route.fulfill({json:{enabled:false}});
  return route.fulfill({status:404,json:{detail:'NOT_FOUND'}});
});
try{
 await page.goto('http://127.0.0.1:5187',{waitUntil:'domcontentloaded'});
 await page.getByLabel('业务数据模式').selectOption('api');
 await page.getByRole('navigation',{name:'业务导航'}).getByRole('button',{name:/验证中心/}).click();
 await page.getByRole('button',{name:'生成质量报告'}).waitFor();
 await page.getByLabel('交易日历').selectOption({label:'SSE · equity · calendar-syn-2 · SYNTHETIC'});
 await page.getByRole('button',{name:'生成质量报告'}).click();
 const result=page.getByRole('region',{name:'日历质量报告'});
 await result.getByText('SYNTHETIC_CENTER ·', {exact:false}).first().waitFor();
 await result.getByText(/无法判定 3/).waitFor();
 assert.match(await result.locator('b').innerText(),/calendar-syn-2/,'report must preserve the selected calendar version');
 await page.getByRole('region',{name:'质量报告历史'}).getByRole('button').click();
 await result.getByText(/缺失 1/).waitFor();
 failReport=true;await page.getByRole('button',{name:'生成质量报告'}).click();
 await page.getByRole('alert').getByText(/QUALITY_UNAVAILABLE/).waitFor();
 assert.equal(await page.getByText('SYNTHETIC / DEMO',{exact:true}).count(),0,'QC API failures must not switch to Demo');
 assert.equal(reportCalls,2);assert.deepEqual(errors,[]);
 console.log('QC API workspace: report execution, history/detail, undetermined evidence and failure isolation: PASS (synthetic fixtures)');
}finally{await browser.close();server.kill('SIGTERM');}
