import { chromium } from '@playwright/test';
import { mkdir, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
const dir = new URL('../artifacts/submission/evidence/web/',import.meta.url);
await mkdir(dir,{recursive:true});
const start = Date.now(), times = [];
const webBase = process.env.RLAB_SUBMISSION_WEB ?? 'http://localhost:5173';
const apiBase = process.env.RLAB_SUBMISSION_API ?? 'http://127.0.0.1:8000';
const browser = await chromium.launch({channel:'msedge',headless:true});
const page = await browser.newPage({viewport:{width:1440,height:960}});
async function shot(name,path,selector){
  const t=Date.now();
  await page.goto(webBase+path);
  if(selector) await page.locator(selector).first().waitFor({timeout:45000});
  await page.waitForLoadState('networkidle', {timeout: 30000}).catch(() => {});
  await page.waitForTimeout(800);
  await page.screenshot({path:fileURLToPath(new URL(name+'.png',dir)),fullPage:false});
  times.push({name,seconds:(Date.now()-t)/1000});
}
try {
  await shot('sys1','/datasets/sys1','.page-title');
  await shot('tohma','/datasets/tohma','.page-title');
  await shot('modeling','/modeling?dataset=ntds','.page-title');
  const t=Date.now();
  const response=await page.request.post(apiBase+'/experiments',{data:{dataset:'ntds',models:['jm','go','mo'],mode:'holdout',n_train:26,n_test:5}});
  if(!response.ok()) throw new Error('experiment: '+response.status()+' '+await response.text());
  const {id}=await response.json();
  times.push({name:'quick NTDS run',seconds:(Date.now()-t)/1000,id});
  await shot('experiment','/experiments/'+id,'[data-testid="param-row-GO"]');
  const rollingStart=Date.now();
  const rolling=await page.request.post(apiBase+'/experiments',{data:{dataset:'sys1',models:['jm','go','mo','iss'],mode:'rolling',rolling:{start:68,refit_every:1},tune:false},timeout:120000});
  if(!rolling.ok()) throw new Error('rolling: '+rolling.status()+' '+await rolling.text());
  const rollingId=(await rolling.json()).id;
  times.push({name:'sys1 four-model rolling',seconds:(Date.now()-rollingStart)/1000,id:rollingId});
  await shot('compare','/experiments/'+rollingId+'/compare','.page-title');
  await shot('diagnose','/diagnose?dataset=sys1&experiment_id='+rollingId,'.page-title');
  await shot('conclusion','/conclusion?dataset=sys1&model=go','[data-testid="conclusion-card-go"]');
  await shot('sys1g','/datasets/sys1g','.page-title');
} finally {
  await writeFile(new URL('dry-run.json',dir),JSON.stringify({times,totalSeconds:(Date.now()-start)/1000},null,2));
  await browser.close();
}


