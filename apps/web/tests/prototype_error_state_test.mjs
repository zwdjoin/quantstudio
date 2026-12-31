import { browserExecutable } from './browser_executable.mjs';
import {chromium} from 'playwright-core';
const browser=await chromium.launch({headless:true,executablePath:browserExecutable()});
try{const page=await browser.newPage({viewport:{width:1440,height:900}});await page.goto('http://127.0.0.1:5173');
for(const theme of ['dark','light']){
 for(const [nav,method,button,title] of [['研究中心','runResearch','运行筛选','筛选失败 · DEMO'],['验证中心','runValidation','运行模拟验证','验证请求失败 · DEMO'],['数据中心','simulateImport','开始模拟导入','模拟导入失败']]){
 await page.getByRole('navigation',{name:'业务导航'}).getByRole('button',{name:new RegExp(nav)}).click();await page.getByRole('button',{name:button,exact:true}).waitFor();
 await page.evaluate(async method=>{const {mockPrototypeAdapter:a}=await import('/src/services/prototype.ts');window.__restore=a[method];a[method]=async()=>{throw Error('explicit synthetic test failure');};},method);
 await page.getByRole('button',{name:button,exact:true}).click();await page.getByText(title,{exact:true}).waitFor();await page.screenshot({path:`docs/ui/reviews/2026-12-21/state-${method}-error-${theme}.png`});
 await page.evaluate(async method=>{const {mockPrototypeAdapter:a}=await import('/src/services/prototype.ts');a[method]=window.__restore;},method);
 }
 if(theme==='dark')await page.getByRole('button',{name:'切换主题'}).click();
}
console.log('three actual pages synthetic adapter rejection and error UI, two themes: PASS');
}finally{await browser.close();}
