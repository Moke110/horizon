import './check-palette.mjs';
import {build} from 'esbuild';
import {mkdir,copyFile,cp,readFile,appendFile,rm} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
process.chdir(fileURLToPath(new URL('.', import.meta.url)));
await rm('dist',{recursive:true,force:true});
await mkdir('dist',{recursive:true});
await build({entryPoints:['src/main/main.ts','src/preload/preload.ts'],outdir:'dist',outExtension:{'.js':'.cjs'},entryNames:'[name]',bundle:true,platform:'node',external:['electron'],format:'cjs'});
await build({entryPoints:['src/renderer/app.tsx'],outfile:'dist/app.js',external:['/assets/brand-*.svg'],bundle:true,platform:'browser',format:'iife'});
const palette = JSON.parse(await readFile('src/palette.json','utf8'));
const themeVariables = Object.entries(palette.light).map(([token,light]) =>
  `  --${token}:light-dark(${light},${palette.dark[token]});`);
themeVariables.push('  --switch-off:'+palette.light['surface-0']+';');
themeVariables.push('  --on-theme:'+palette.light['text-2']+';');
await appendFile('dist/app.css', '\n:root {\n'+themeVariables.join('\n')+'\n}\n');
await copyFile('src/renderer/index.html','dist/index.html');

await copyFile('node_modules/pdfjs-dist/build/pdf.min.mjs','dist/pdf.mjs');
await copyFile('node_modules/pdfjs-dist/build/pdf.worker.min.mjs','dist/pdf.worker.mjs');
await copyFile('node_modules/pdfjs-dist/LICENSE','dist/PDFjs-LICENSE');
for(const assets of ['standard_fonts','cmaps'])await cp('node_modules/pdfjs-dist/'+assets,'dist/'+assets,{recursive:true});
await cp('src/renderer/icons','dist/icons',{recursive:true});

await cp('assets','dist/assets',{recursive:true});
