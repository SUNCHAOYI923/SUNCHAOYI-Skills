#!/usr/bin/env node
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const Review = require('../assets/review.js');
const assets = path.resolve(__dirname, '../assets');
const usage = 'node build.cjs <清单或报告.json> [面板.html] [报告.json]';
const payloadTag = '<script id="payload" type="application/json">';
const utf8 = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true});
const read = file => utf8.decode(fs.readFileSync(file));
const lf = text => text.replace(/\r\n?/g, '\n');
const slash = name => name.replaceAll('\\', '/');

function identity(file) {
  const stat = fs.statSync(file, {bigint:true});
  if (!stat.isFile()) throw Error(`请指定文件而非目录：${file}`);
  return stat.ino ? `${stat.dev}:${stat.ino}` : fs.realpathSync(file);
}

// Search LF text, then map both ends back to the exact source, including BOM and CRLF.
function locator(content, file) {
  const bom = Number(content.startsWith('\uFEFF'));
  const text = lf(content.slice(bom));
  const lines = Review.lineStarts(text), rawLines = Review.lineStarts(content);
  function raw(pos) {
    const i = Review.lineAt(lines, pos);
    return rawLines[i] + pos - lines[i] + (i === 0 ? bom : 0);
  }
  return (item, number) => {
    const {category, original, replacement, reason, line, before='', after=''} = item;
    const where = `${file} 第 ${number} 条`;
    if (typeof original !== 'string' || typeof replacement !== 'string' || (!original && !before && !after)) {
      throw Error(`${where} 需要 original 和 replacement。插入时请写明 before 或 after。`);
    }
    const left = lf(before), target = lf(original), key = left + target + lf(after);
    const hits = [];
    for (let i = text.indexOf(key); i !== -1; i = text.indexOf(key, i+1)) {
      const pos = i + left.length, row = Review.lineAt(lines, pos);
      if (line == null || row + 1 === line) hits.push({pos, row});
      if (hits.length === 6) break;
    }
    if (!hits.length) throw Error(`${where} 未匹配。请核对当前原文、行号和相邻文字。`);
    if (hits.length > 1) {
      const locations = hits.slice(0,5).map(({pos,row}) => `${row+1}:${pos-lines[row]+1}`);
      throw Error(`${where} 匹配多处（行:列 ${locations.join('、')}${hits.length>5?'…':''}），请补 line 或紧邻的 before / after。`);
    }
    const {pos,row} = hits[0], start = raw(pos), end = raw(pos + target.length);
    const change = lf(replacement);
    if (change === target) throw Error(`${where} 没有改动。请删除此项或单列待核实问题。`);
    const eol = content.slice(rawLines[row], rawLines[row+1]).match(/\r\n?|\n/) || content.match(/\r\n?|\n/);
    return {category, status:category === 'direct' ? 'auto' : 'pending', start, end,
            original:content.slice(start,end), replacement:change.replaceAll('\n', eol?.[0] || '\n'), reason};
  };
}

function build(spec, dir, protectedFiles) {
  if (spec.schemaVersion != null) return spec;
  if (!Array.isArray(spec.documents) || !spec.documents.length || spec.findings != null) {
    throw Error('清单需要 documents 数组，每份笔记的 findings 写在该笔记内。');
  }
  const root = path.resolve(dir, spec.root || '.');
  const sources = new Map(), seen = new Set(), documents = [], findings = [];
  let repeated = 0;
  for (const entry of spec.documents) {
    const file = path.resolve(root, slash(entry.path));
    const inline = Object.hasOwn(entry, 'content');
    if (inline && typeof entry.content !== 'string') {
      throw Error(`${entry.path} 的 content 必须为字符串。需要从文件读取时请省略此字段。`);
    }
    const key = inline ? 'inline:' + file : identity(file);
    if (!inline) protectedFiles.add(key);
    if (!sources.has(key)) {
      const content = inline ? entry.content : read(file);
      const id = 'd' + (documents.length + 1);
      documents.push({id, path:file, content});
      sources.set(key, {id, content, locate:locator(content, entry.path)});
    }
    const src = sources.get(key);
    if (inline && src.content !== entry.content) throw Error(`${entry.path} 有两份不同的原文。`);
    for (const [i, item] of (entry.findings ?? []).entries()) {
      const edit = src.locate(item, i + 1);
      const signature = JSON.stringify([src.id, edit]);
      if (seen.has(signature)) { repeated++; continue; }
      seen.add(signature);
      findings.push({id:'f'+(findings.length+1), documentId:src.id, ...edit});
    }
  }
  // Preserve relative structure under the chosen root. For outside paths avoid embedding machine paths.
  let labels;
  const rel = documents.map((doc,i) => {
    const name = slash(path.relative(root, doc.path));
    if (!name.startsWith('../') && !path.isAbsolute(name)) return name;
    labels ??= Review.labels(documents.map(d => d.path));
    return labels[i];
  });
  documents.forEach((d, i) => { d.path = rel[i]; });
  if (repeated || sources.size < spec.documents.length) {
    console.log(`已合并 ${spec.documents.length-sources.size} 份重复笔记和 ${repeated} 条重复建议。`);
  }
  return {schemaVersion:1, title:spec.title || '笔记审查', documents, findings};
}

function bundle(report) {
  const asset = name => read(path.join(assets, name));
  const data = JSON.stringify(report).replaceAll('<', '\\u003c');
  // Replace the template-only welcome screen and example with the actual report.
  const page = asset('dashboard.html')
    .replace(/<link rel="stylesheet" href="([\w.-]+\.css)">/g, (_,name) => `<style>${asset(name)}</style>`)
    .replace(/<script src="([\w.-]+\.js)"><\/script>/g, (_,name) => `<script>${asset(name)}</script>`);
  const start = /<main id="start">[\s\S]*?<\/main>/;
  if (!start.test(page)) throw Error('面板模板缺少报告位置。');
  return page.replace(start, () => payloadTag + data + '</script>');
}

function main([input, html, json, ...extra]) {
  if (input === '--help') return console.log(usage);
  if (!input || extra.length) throw Error(usage);
  const src = path.resolve(input), dir = path.dirname(src);
  const output = path.resolve(html || path.join(dir, path.parse(src).name + '.html'));
  if (!/\.html?$/i.test(output) || (json && !/\.json$/i.test(json))) throw Error(usage);
  const protectedFiles = new Set([identity(src), identity(path.join(assets, 'dashboard.html'))]);
  const spec = JSON.parse(read(src).replace(/^\uFEFF/, ''));
  const report = build(spec, dir, protectedFiles);
  Review.index(report);
  const files = json ? [output, path.resolve(json)] : [output];
  for (const file of files) {
    if (!fs.existsSync(file)) continue;
    const key = identity(file);
    if (protectedFiles.has(key)) throw Error(`输出与输入文件或另一输出重合：${file}`);
    if (file === output && !html && !read(file).includes(payloadTag)) {
      throw Error(`已有同名文件 ${file}，请指定其他面板路径。`);
    }
    protectedFiles.add(key);
  }
  for (const file of files) {
    fs.mkdirSync(path.dirname(file), {recursive:true});
    fs.writeFileSync(file, file === output ? bundle(report) : JSON.stringify(report,null,2), 'utf8');
    console.log(file);
  }
  const count = report.findings.filter(f => f.status === 'pending').length;
  console.log(`${report.documents.length} 份笔记，共 ${report.findings.length} 条建议，${count} 条待确认。`);
}
try { main(process.argv.slice(2)); }
catch (err) { console.error(err.message); process.exitCode = 1; }
