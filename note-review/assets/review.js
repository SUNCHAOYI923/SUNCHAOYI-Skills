// Shared by the offline dashboard and the report builder. Offsets count UTF-16 code units.
'use strict';
const Review = (() => {
  const categories = {
    direct: '直接错误', language: '语言润色', proof: '证明补充',
    consistency: '一致性', reference: '引用与结构'
  };
  const applied = f => f.status === 'auto' || f.status === 'accepted';
  const nonempty = value => typeof value === 'string' && value.trim().length > 0;
  // A zero-width insertion can match inside a surrogate pair or a CRLF sequence.
  const splitsPair = (text, at) => at > 0 && /\r\n|[\uD800-\uDBFF][\uDC00-\uDFFF]/.test(text.slice(at-1, at+1));
  const unpairedSurrogate = /[\uD800-\uDFFF]/u;

  function lineStarts(text) {
    const starts = [0];
    for (const m of text.matchAll(/\r\n?|\n/g)) starts.push(m.index + m[0].length);
    return starts;
  }

  function lineAt(starts, offset) {
    let lo = 0, hi = starts.length;
    while (lo + 1 < hi) {
      const mid = Math.floor((lo + hi) / 2);
      if (starts[mid] <= offset) lo = mid;
      else hi = mid;
    }
    return lo;
  }

  // Include only as much of each parent path as is needed to tell names apart.
  function labels(paths) {
    const parts = paths.map(p => p.replaceAll('\\', '/').split('/'));
    const counts = new Map();
    for (const p of parts) {
      for (let i = p.length - 1; i >= 0; i--) {
        const suffix = p.slice(i).join('/').toLowerCase();
        counts.set(suffix, (counts.get(suffix) || 0) + 1);
      }
    }
    return parts.map(p => {
      let i = p.length - 1;
      while (i > 0 && counts.get(p.slice(i).join('/').toLowerCase()) > 1) i--;
      return p.slice(i).join('/');
    });
  }

  function index(report) {
    if (report?.schemaVersion !== 1 || !Array.isArray(report.documents) ||
        !report.documents.length || !Array.isArray(report.findings)) {
      throw Error('请选择第 1 版审查报告或导出的决定 JSON。');
    }
    const docs = new Map(), paths = new Set(), ids = new Set();
    for (const d of report.documents) {
      if (!nonempty(d?.id) || docs.has(d.id) || !nonempty(d.path) || typeof d.content !== 'string') {
        throw Error('笔记的 id 重复或缺少 id、path、content。');
      }
      const path = d.path.replaceAll('\\', '/');
      if (unpairedSurrogate.test(d.content)) throw Error(path + ' 含不完整的 Unicode 字符。');
      if (paths.has(path)) throw Error(`多份笔记使用相同的路径：${path}。请先区分文件。`);
      paths.add(path);
      docs.set(d.id, { ...d, items: [], starts: lineStarts(d.content) });
    }
    for (const f of report.findings) {
      const doc = docs.get(f?.documentId);
      if (!doc || !nonempty(f.id) || ids.has(f.id) || typeof f.category !== 'string' || !Object.hasOwn(categories, f.category) ||
          (f.category === 'direct' ? f.status !== 'auto' : !['pending','accepted','rejected'].includes(f.status)) ||
          typeof f.original !== 'string' || typeof f.replacement !== 'string' || !nonempty(f.reason)) {
        throw Error(`${f?.id || '发现'} 的编号、文档、类别、状态或内容无效。`);
      }
      const {start, end} = f;
      if (!Number.isInteger(start) || !Number.isInteger(end) || start < 0 || end < start ||
          end > doc.content.length || doc.content.slice(start, end) !== f.original ||
          splitsPair(doc.content, start) || splitsPair(doc.content, end)) {
        throw Error(`${doc.path} 中的 ${f.id} 与原文位置不符。请从当前原文重新生成。`);
      }
      if (f.original === f.replacement) throw Error(`${doc.path} 中的 ${f.id} 没有改动。`);
      if (unpairedSurrogate.test(f.replacement)) throw Error(f.id + ' 的替换文本含不完整的 Unicode 字符。');
      ids.add(f.id);
      doc.items.push(f);
    }
    for (const doc of docs.values()) {
      doc.items.sort((a,b) => a.start - b.start || a.end - b.end);
      for (let i = 1; i < doc.items.length; i++) {
        const a = doc.items[i-1], b = doc.items[i];
        if (b.start < a.end || a.start === b.start) {
          throw Error(`${doc.path} 第 ${lineAt(doc.starts, b.start)+1} 行的 ${a.id} 与 ${b.id} 重叠，请合并修改。`);
        }
      }
    }
    return docs;
  }

  // Match the original pending report, even after exporting and importing decisions.
  function snapshot(report) {
    const {exportedAt, ...base} = report;
    base.findings = report.findings.map(f => f.category === 'direct' ? f : {...f, status:'pending'});
    return JSON.stringify(base);
  }

  function revise(doc) {
    let pos = 0;
    const parts = [];
    for (const f of doc.items) {
      if (!applied(f)) continue;
      parts.push(doc.content.slice(pos, f.start), f.replacement);
      pos = f.end;
    }
    return { path: doc.path, content: parts.join('') + doc.content.slice(pos) };
  }

  return { categories, applied, lineStarts, lineAt, labels, index, snapshot, revise };
})();
if (typeof module !== 'undefined') module.exports = Review;
