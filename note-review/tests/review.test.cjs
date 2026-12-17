'use strict';
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const Review = require('../assets/review.js');

function fixture(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'note-review-'));
  const file = name => path.join(dir, name);
  t.after(() => {
    for (const name of fs.readdirSync(dir)) fs.unlinkSync(file(name));
    fs.rmdirSync(dir);
  });
  function build(spec) {
    fs.writeFileSync(file('spec.json'), JSON.stringify(spec));
    execFileSync(process.execPath, [path.resolve(__dirname, '../scripts/build.cjs'),
      'spec.json', 'panel.html', 'report.json'], {cwd:dir, stdio:'pipe'});
    return JSON.parse(fs.readFileSync(file('report.json'), 'utf8'));
  }
  return {file, build};
}

test('build and revise preserve source bytes, deduplicate hard links and apply only chosen edits', t => {
  const {file, build} = fixture(t);
  const text = '\uFEFF📘 起\r\n重复\r\n重复\r\n结束。\r\n</script>';
  fs.writeFileSync(file('a.md'), text);
  fs.linkSync(file('a.md'), file('alias.md'));
  const fix = {category:'direct', original:'重复', line:3, replacement:'修正\n下一行', reason:'排版'};
  const report = build({documents:[
    {path:'a.md', findings:[
      {category:'proof', original:'', before:'结束。', replacement:'补证', reason:'缺一步'},
      fix,
      {category:'language', original:'起', replacement:'开头', reason:'待确认'},
      {category:'language', original:'结束', replacement:'完', reason:'保留原文'}
    ]},
    {path:'alias.md', findings:[fix]},
    {path:'empty.md', content:''}
  ]});
  assert.equal(report.documents.length, 2);
  assert.equal(report.findings.length, 4);
  const page = fs.readFileSync(file('panel.html'), 'utf8');
  const payload = page.match(/<script id="payload" type="application\/json">([\s\S]*?)<\/script>/);
  assert.deepEqual(JSON.parse(payload[1]), report);
  report.findings[0].status = 'accepted';
  report.findings[3].status = 'rejected';
  const docs = Review.index(report);
  assert.deepEqual([...docs.values()].map(Review.revise), [
    {path:'a.md', content:'\uFEFF📘 起\r\n重复\r\n修正\r\n下一行\r\n结束。补证\r\n</script>'},
    {path:'empty.md', content:''}
  ]);
  assert.equal(fs.readFileSync(file('alias.md'), 'utf8'), text);
});

test('ambiguous edits, invalid inline content and outputs linked to notes fail before writing', t => {
  const {file, build} = fixture(t);
  fs.writeFileSync(file('a.md'), '甲甲');
  const item = {category:'direct', original:'甲', replacement:'乙', reason:'笔误'};
  const run = entry => build({documents:[{path:'a.md', ...entry}]});
  assert.throws(() => run({findings:[item]}), /匹配多处/);
  assert.throws(() => run({content:null}), /content/);
  fs.linkSync(file('a.md'), file('panel.html'));
  assert.throws(() => run({}), /输出与输入/);
  assert.equal(fs.readFileSync(file('a.md'), 'utf8'), '甲甲');
});

function sample() {
  return {schemaVersion:1, documents:[{id:'d', path:'a.md', content:'📘\r\n甲乙'}], findings:[
    {id:'f', documentId:'d', category:'language', status:'pending',
      original:'甲', start:4, end:5, replacement:'丙', reason:'澄清'}
  ]};
}

test('decision exports match the original progress key but changed text or suggestions do not', () => {
  const key = JSON.stringify(sample());
  const report = sample();
  report.exportedAt = '2026-01-01T00:00:00.000Z';
  report.findings[0].status = 'accepted';
  assert.equal(Review.snapshot(report), key);
  assert.equal(report.findings[0].status, 'accepted');
  report.findings[0].replacement = '丁';
  assert.notEqual(Review.snapshot(report), key);
  const changed = sample();
  changed.documents[0].content += '。';
  assert.notEqual(Review.snapshot(changed), key);
});

test('import rejects inconsistent edits and ambiguous document paths', () => {
  const report = sample();
  const f = report.findings[0];
  for (const change of [{original:'乙'}, {replacement:'甲'}, {status:'auto'}, {replacement:'\ud800'},
    {start:1, end:1, original:''}, {start:3, end:3, original:''}]) {
    assert.throws(() => Review.index({...report, findings:[{...f, ...change}]}));
  }
  assert.throws(() => Review.index({...report, findings:[f, {...f, id:'g'}]}), /重叠/);
  report.documents.push({...report.documents[0], id:'e'});
  assert.throws(() => Review.index(report), /相同的路径/);
});
