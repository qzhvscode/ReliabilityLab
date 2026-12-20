// 打包成单个文件 ../public/intro.html，由前端直接提供：npm ci && npm run build
import { build } from 'esbuild';
import { readFileSync, writeFileSync } from 'node:fs';

const data = JSON.parse(readFileSync('src/data.json', 'utf8'));
const { outputFiles } = await build({
  entryPoints: ['src/main.js'], bundle: true, minify: true, write: false, format: 'iife', target: 'es2022',
  tsconfigRaw: {}, // 不读取上级目录的 tsconfig.json，保证产物只由本目录决定
});
const html = readFileSync('src/page.html', 'utf8')
  .replace('__MAX__', String(Math.max(...data.intervals)))
  .replace('__START__', String(data.start))
  .replace('__SCRIPT__', () => outputFiles[0].text.replaceAll('</script', '<\\/script'));
writeFileSync('../public/intro.html', html);
console.log(`public/intro.html ${(html.length / 1024).toFixed(0)} KB`);
