import { browserExecutable } from './browser_executable.mjs';
import assert from 'node:assert/strict';
import {chromium} from 'playwright-core';
const browser=await chromium.launch({headless:true,executablePath:browserExecutable()});
try{
 const page=await browser.newPage({viewport:{width:1440,height:900}});await page.goto('http://127.0.0.1:5173');
 await page.getByRole('textbox',{name:'Dashboard 证券搜索'}).fill('600519');await page.getByRole('option').getByText('贵州茅台').click();
 const read=()=>page.locator('.price-subchart .subchart-host').evaluate(n=>({candles:JSON.parse(n.dataset.candleSeries||'[]'),ma:JSON.parse(n.dataset.maSeries||'[]')}));
 await page.waitForFunction(()=>document.querySelector('.price-subchart .subchart-host')?.dataset.maSeries);
 await page.getByLabel('MA 周期',{exact:true}).fill('8');await page.getByText('MA8　MA10　MA20　MA60',{exact:true}).waitFor();await page.waitForFunction(()=>{const host=document.querySelector('.price-subchart .subchart-host');if(!host?.dataset.candleSeries||!host.dataset.maSeries)return false;const candles=JSON.parse(host.dataset.candleSeries),ma=JSON.parse(host.dataset.maSeries);if(candles.length<8||!ma.length)return false;const expected=candles.slice(-8).reduce((sum,row)=>sum+row.close,0)/8;return Math.abs(ma.at(-1).value-expected)<1e-8;});
 const data=await read();const expected=data.candles.slice(-8).reduce((sum,row)=>sum+row.close,0)/8;assert.ok(Math.abs(data.ma.at(-1).value-expected)<1e-8,'actual MA series matches independently averaged candles');
 const rsi=()=>page.locator('.rsi-subchart .subchart-host').evaluate(n=>JSON.parse(n.dataset.rsiSeries||'[]'));
 const initial=await rsi();await page.locator('.prototype-market-list button').filter({hasText:'300750'}).click();await page.waitForFunction(previous=>{const host=document.querySelector('.rsi-subchart .subchart-host');if(!host?.dataset.rsiSeries)return false;return JSON.stringify(JSON.parse(host.dataset.rsiSeries))!==JSON.stringify(previous);},initial);const changed=await rsi();assert.notDeepEqual(changed,initial,'security changes actual RSI series');
 await page.getByRole('button',{name:'周K',exact:true}).click();await page.waitForFunction(previous=>{const host=document.querySelector('.rsi-subchart .subchart-host');if(!host?.dataset.rsiSeries)return false;return JSON.stringify(JSON.parse(host.dataset.rsiSeries))!==JSON.stringify(previous);},changed);const weekly=await rsi();assert.notDeepEqual(weekly,changed,'period changes actual RSI series');
 const {candles}=await read();let gains=0,losses=0;for(let i=candles.length-14;i<candles.length;i++){const delta=candles[i].close-candles[i-1].close;gains+=Math.max(0,delta);losses+=Math.max(0,-delta);}const expectedRsi=losses===0?100:100-100/(1+gains/losses);assert.ok(Math.abs(weekly.at(-1).value-expectedRsi)<1e-8);
 console.log('MA legend and actual sequence, security/period RSI sequence and independent value: PASS');
}finally{await browser.close();}
