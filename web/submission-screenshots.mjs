import { chromium } from '@playwright/test';
import { mkdir, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
const dir = new URL('../artifacts/submission/evidence/web/',import.meta.url);
await mkdir(dir,{recursive:true});
const start = Date.now(), times = [];
const browser = await chromium.launch({channel:'msedge',headless:true});
const page = await browser.newPage({viewport:{width:1440,height:960}});
async function shot(name,path,selector){
  const t=Date.now();
  await page.goto('http://localhost:5173'+path);
  if(selector) await page.locator(selector).first().waitFor({timeout:45000});
  await page.waitForTimeout(1200);
  await page.screenshot({path:fileURLToPath(new URL(name+'.png',dir)),fullPage:false});
  times.push({name,seconds:(Date.now()-t)/1000});
}
try {
  await shot('sys1','/datasets/sys1','.page-title');
  await shot('tohma','/datasets/tohma','.page-title');
  await shot('modeling','/modeling?dataset=ntds','.page-title');
  const t=Date.now();
  const response=await page.request.post('http://127.0.0.1:8000/experiments',{data:{dataset:'ntds',models:['jm','go','mo'],mode:'holdout',n_train:26,n_test:5}});
  if(!response.ok()) throw new Error('experiment: '+response.status()+' '+await response.text());
  const {id}=await response.json();
  times.push({name:'quick NTDS run',seconds:(Date.now()-t)/1000,id});
  await shot('experiment','/experiments/'+id,'[data-testid="param-row-GO"]');
  await shot('compare','/experiments/'+id+'/compare','.page-title');
  await shot('diagnose','/diagnose?dataset=sys1','.page-title');
  await shot('conclusion','/conclusion?dataset=sys1','.page-title');
  await shot('sys1g','/datasets/sys1g','.page-title');
} finally {
  await writeFile(new URL('dry-run.json',dir),JSON.stringify({times,totalSeconds:(Date.now()-start)/1000},null,2));
  await browser.close();
}


