import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';
const browser = await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
try {
 const page=await browser.newPage({viewport:{width:1440,height:900}});
 await page.goto('http://127.0.0.1:5173');
 await page.getByRole('textbox',{name:'Dashboard 证券搜索'}).fill('600519');
 await page.getByRole('option').getByText('贵州茅台').click();
 const hosts=page.locator('.subchart-host'); await page.locator('.rsi-subchart').waitFor({state:'visible'}); await page.locator('.market-subchart').nth(3).waitFor({state:'visible'});
 const box=await hosts.first().boundingBox();
 const ranges=()=>hosts.evaluateAll(nodes=>nodes.map(n=>JSON.parse(n.dataset.visibleRange||'null')));
 await page.waitForTimeout(400); const before=await ranges();
 await page.mouse.move(box.x+box.width/2,box.y+box.height/2); await page.mouse.wheel(0,-350); await page.waitForTimeout(400);
 const after=await ranges(); assert.ok(after.every(Boolean)); assert.ok(Math.abs((after[0].to-after[0].from)-(before[0].to-before[0].from))>1,'real wheel changes visible span');
 for(const range of after) assert.ok(Math.abs(range.from-after[0].from)<0.1 && Math.abs(range.to-after[0].to)<0.1,'wheel ranges synchronized');
 await page.mouse.down();await page.mouse.move(box.x+box.width/2+90,box.y+box.height/2,{steps:10});await page.mouse.up();await page.waitForTimeout(300);
 const dragged=await ranges();assert.ok(Math.abs(dragged[0].from-after[0].from)>0.1,'drag changes range');
 for(const range of dragged) assert.ok(Math.abs(range.from-dragged[0].from)<0.1);
 await page.setViewportSize({width:1920,height:1080});await page.waitForTimeout(300);assert.ok((await hosts.first().boundingBox()).width>box.width);
 await page.getByLabel('Demo 图表指标').selectOption('EMA'); await page.waitForTimeout(250);
 const current=await hosts.first().boundingBox(); await page.mouse.move(current.x+current.width*.6,current.y+current.height*.5); await page.waitForTimeout(100);
 const times=await hosts.evaluateAll(nodes=>nodes.map(n=>n.dataset.crosshairTime)); assert.ok(times[0]); assert.ok(times.every(t=>t===times[0]),'crosshair event time propagated');
 await page.getByLabel('MA 周期',{exact:true}).fill('8');await page.waitForTimeout(250);
 await page.getByRole('button',{name:'切换属性栏'}).click();await page.getByRole('slider',{name:'属性栏宽度'}).fill('300');await page.waitForTimeout(300);
 assert.ok((await hosts.first().boundingBox()).width<current.width,'property panel resizes charts');
 await page.getByRole('button',{name:'切换底部面板'}).click();await page.waitForTimeout(250);
 assert.ok((await hosts.first().boundingBox()).height<current.height,'dock resizes charts');
 console.log('real Chrome wheel, drag, four time ranges and resize: PASS');
}finally{await browser.close();}
