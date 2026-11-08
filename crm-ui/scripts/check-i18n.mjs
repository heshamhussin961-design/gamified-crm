import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import ts from 'typescript';
const require=createRequire(import.meta.url),root=path.resolve('src'),arabic=/[\u0600-\u06ff]/,failures=[];
const parse=p=>ts.createSourceFile(p,fs.readFileSync(p,'utf8'),ts.ScriptTarget.Latest,true);
const dictionaries={};
for(const file of ['en.ts','serverMessages.ts']){
 const seen=new Set();const visit=n=>{if(ts.isPropertyAssignment(n)&&ts.isStringLiteral(n.name)&&ts.isStringLiteral(n.initializer)){
  if(seen.has(n.name.text))failures.push(`${file}: duplicate translation ${n.name.text}`);seen.add(n.name.text);
  if(arabic.test(n.initializer.text))failures.push(`${file}: Arabic in English value ${n.name.text}`);
  dictionaries[n.name.text]=n.initializer.text;
 }ts.forEachChild(n,visit);};visit(parse(path.join(root,file)));
}
const exceptions=new Set(['companyBrand.ts','main.tsx','en.ts','serverMessages.ts']); // branding data, diagnostic logs and dictionary keys
function scan(dir){for(const name of fs.readdirSync(dir)){
 const file=path.join(dir,name);if(fs.statSync(file).isDirectory()){scan(file);continue;}
 if(!/\.tsx?$/.test(name)||exceptions.has(name))continue;
 const sf=parse(file),loc=n=>`${path.relative(root,file)}:${sf.getLineAndCharacterOfPosition(n.getStart()).line+1}`;
 const visit=n=>{
  if(ts.isCallExpression(n)&&n.expression.getText(sf)==='t'&&ts.isStringLiteralLike(n.arguments[0])){
   const key=n.arguments[0].text;if(arabic.test(key)&&!dictionaries[key])failures.push(`${loc(n)}: missing English translation ${key}`);
   if(dictionaries[key]){const slots=s=>[...s.matchAll(/\{\d+\}/g)].map(m=>m[0]).sort().join();if(slots(key)!==slots(dictionaries[key]))failures.push(`${loc(n)}: changed placeholders ${key}`);}
  }
  if((ts.isStringLiteralLike(n)||ts.isJsxText(n))&&arabic.test(n.text)){
   const parent=n.parent,translated=ts.isCallExpression(parent)&&parent.expression.getText(sf)==='t'&&parent.arguments[0]===n;
   if(!translated)failures.push(`${loc(n)}: unlocalized Arabic literal ${n.text.slice(0,80)}`);
  }
  if(ts.isTemplateExpression(n)&&[n.head,...n.templateSpans.map(s=>s.literal)].some(s=>arabic.test(s.text)))failures.push(`${loc(n)}: unlocalized Arabic template`);
  ts.forEachChild(n,visit);
 };visit(sf);
}}
scan(root);
// Reproduce the locale mutation caused by a lazily loaded UI dependency.
const source=fs.readFileSync(path.join(root,'dates.ts'),'utf8');
const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,esModuleInterop:true}}).outputText;
const dayjs=require('dayjs');require('dayjs/locale/zh-cn');
for(const english of [false,true]){
 const output={};vm.runInNewContext(compiled,{exports:output,require:id=>id==='./i18n'?{isEn:english}:require(id)});
 dayjs.locale('zh-cn');
 const date=output.dt('2026-11-07T22:43:00');
 assert(!/[\u3400-\u9fff]/.test(date));assert(date.includes(english?'Nov':'نوفمبر'));assert(date.includes(english?'pm':'م'));
 assert.equal(output.dt(undefined),'—');assert.equal(output.d('2026-11-07'),english?'7 Nov 2026':'7 نوفمبر 2026');
 assert(!/[\u3400-\u9fff]/.test(output.ago(new Date().toISOString())));
}
// Translate only recognized application counters, preserving original data.
const i18nSource=ts.transpileModule(fs.readFileSync(path.join(root,'i18n.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText;
const localized={};vm.runInNewContext(i18nSource,{exports:localized,localStorage:{getItem:()=> 'en'},document:{documentElement:{}},require:id=>id==='./companyBrand'?{companyLabel:s=>s}:id==='./en'?{EN:dictionaries}:{SERVER_EN:dictionaries}});
assert.equal(localized.systemText('عدد المشاريع: 2103'),'Project count: 2103');
assert.equal(localized.systemText('إجمالي العمولات: 10,000 د.إ'),'Total commissions: 10,000 AED');
assert.equal(localized.systemText('خطأ: غير موجود'),'Error: Not found');
assert.equal(localized.systemText('اسم العميل الأصلي'),'اسم العميل الأصلي');
if(failures.length){console.error(failures.join('\n'));process.exit(1);}
console.log('Interface translation coverage and Arabic/English date regression checks passed.');
