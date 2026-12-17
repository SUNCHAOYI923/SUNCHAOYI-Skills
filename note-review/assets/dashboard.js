(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const escape = value => String(value).replace(/[&<>"']/g, c =>
    ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const icon = name => `<svg aria-hidden="true"><use href="#${name}"/></svg>`;
  const tabNames = {pending:'待确认', done:'已处理', auto:'自动修正'};
  const group = f => f.status === 'accepted' || f.status === 'rejected' ? 'done' : f.status;
  const pageSize = 24;
  let report, docs, rows = [], visible = [], tab, selected, limit, active;
  let storageKey, unsaved = false, requestId = 0;
  const history = [], contexts = new Set(), sources = new Set();

  function notify(message) {
    $('notice').textContent = message;
    $('notice').hidden = false;
    clearTimeout(notify.timer);
    notify.timer = setTimeout(() => $('notice').hidden = true, 4500);
  }

  // Local storage contains only decisions for this exact snapshot. Export works even if storage is blocked.
  const decisions = () => rows.map(({f}) => f.status[0]).join('');
  async function progressKey(text) {
    const bytes = new TextEncoder().encode(text);
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    return 'note-review:' + Array.from(hash, n => n.toString(16).padStart(2,'0')).join('');
  }

  async function savedProgress(data) {
    try {
      const key = await progressKey(Review.snapshot(data));
      let states = localStorage.getItem(key);
      // Older dashboards keyed imported files by the entire JSON, including decisions.
      if (states == null && (data.exportedAt || data.findings.some(f => group(f) === 'done'))) {
        states = localStorage.getItem(await progressKey(JSON.stringify(data)));
      }
      return {key, states};
    } catch { return {}; }
  }

  function save(write = true) {
    if (storageKey && write) {
      try { localStorage.setItem(storageKey, decisions()); }
      catch { storageKey = null; }
    }
    $('saveState').textContent = storageKey ? '在此浏览器自动保存进度' : '导出决定可保存进度';
  }

  async function load(file) {
    const request = ++requestId;
    try {
      const text = file ? new TextDecoder('utf-8', {fatal:true}).decode(await file.arrayBuffer()) : $('payload').textContent;
      const data = JSON.parse(text);
      const next = Review.index(data);
      const progress = await savedProgress(data);
      // Keep the current report usable until the latest request is ready.
      if (request === requestId) showReport(data, next, progress, Boolean(file));
    } catch (err) {
      if (request === requestId) notify('导入失败。' + err.message);
    }
  }

  function showReport(data, next, {key,states}, imported) {
    if (unsaved && !storageKey && !confirm('当前进度尚未导出，继续导入将替换它。')) return;
    storageKey = key;
    docs = next;
    report = data;
    const labels = Review.labels(data.documents.map(d => d.path));
    rows = [];
    [...docs.values()].forEach((doc,i) => {
      doc.label = labels[i];
      for (const f of doc.items) {
        rows.push({doc, f, id:rows.length, line:Review.lineAt(doc.starts, f.start)+1});
      }
    });
    history.length = 0;
    contexts.clear();
    sources.clear();
    unsaved = false;
    const hasDecisions = data.exportedAt || rows.some(({f}) => group(f) === 'done');
    if (states?.length === rows.length && states !== decisions() &&
        ((!imported && !hasDecisions) || confirm('此报告在本机有不同的审查进度。确定恢复本机进度吗？选择“取消”会使用文件中的决定。'))) {
      rows.forEach(({f}, i) => {
        if (f.category !== 'direct') f.status = {a:'accepted', r:'rejected', p:'pending'}[states[i]] || f.status;
      });
    }
    // Merely opening an untouched report should not create a conflict with an imported file.
    save(states != null || hasDecisions);
    const title = typeof data.title === 'string' ? data.title.trim() : '';
    $('reportTitle').textContent = $('reportTitle').title = title;
    $('reportTitle').hidden = !title || title === '笔记审查';
    document.title = $('reportTitle').hidden ? '笔记审查' : title + ' · 笔记审查';
    $('start')?.remove();
    $('payload')?.remove();
    $('tools').hidden = $('desk').hidden = false;
    $('exportNotes').title = docs.size === 1 ? '导出修订后的笔记' : `导出全部 ${docs.size} 份笔记的修订 JSON`;
    $('category').innerHTML = '<option value="">全部类别</option>' +
      Object.entries(Review.categories).filter(([key]) => key !== 'direct' && rows.some(r => r.f.category === key))
        .map(([key,label]) => `<option value="${key}">${label}</option>`).join('');
    renderChanges();
    selectDocument('');
  }

  function selectDocument(id) {
    selected = id;
    const items = id ? docs.get(id).items : report.findings;
    tab = Object.keys(tabNames).find(key => items.some(f => group(f) === key)) || 'pending';
    renderQueue();
    resetList(true);
  }

  function renderQueue() {
    $('undoLast').disabled = history.length === 0;
    const counts = new Map();
    let total = 0, left = 0;
    for (const {f} of rows) {
      if (f.status !== 'auto') total++;
      if (f.status === 'pending') {
        counts.set(f.documentId, (counts.get(f.documentId) || 0) + 1);
        left++;
      }
    }
    const pct = total ? Math.floor((total-left) * 100 / total) : 100;
    $('percent').textContent = pct + '%';
    $('progressRing').style.setProperty('--done', pct + '%');
    $('progressText').textContent = total ? `已处理 ${total-left} / ${total} 条` : '无需人工确认';
    $('fileCount').textContent = docs.size + ' 份';
    const item = (id, label, path, n) => `<button data-doc="${escape(id)}" aria-pressed="${id === selected}"
      title="${escape(path)} · ${n} 条待确认">${icon(id || docs.size === 1 ? 'file' : 'stack')}
      <span class="filename" dir="auto">${escape(label)}</span>
      ${n ? `<span class="num">${n}</span>` : icon('tick')}</button>`;
    $('queue').innerHTML = (docs.size > 1 ? item('', '全部笔记','全部笔记',left) : '') +
      [...docs.values()].map(d => item(docs.size === 1 ? '' : d.id,d.label,d.path,counts.get(d.id)||0)).join('');
  }

  function location(row) {
    return `<span class="path" title="${escape(row.doc.path)}">${escape(row.doc.label)}</span>
      <span class="line">第 ${row.line} 行</span>`;
  }

  function context({f,doc,line}) {
    const end = Review.lineAt(doc.starts, Math.max(f.start, f.end-1));
    const from = doc.starts[Math.max(line-2,0)], to = doc.starts[end+2];
    return `<div class="context">${escape(doc.content.slice(from, f.start))}<mark>${escape(f.original || '▏')}</mark>${escape(doc.content.slice(f.end,to).replace(/\s+$/,''))}</div>`;
  }

  // Preserve complete TeX expressions in preview. In source view highlight the changed span.
  const math = /(?:\$|\\[([])/;
  function diff(f, raw) {
    const a = Array.from(f.original), b = Array.from(f.replacement);
    let start = 0, tail = 0;
    if (raw || (!math.test(f.original) && !math.test(f.replacement))) {
      const n = Math.min(a.length,b.length);
      while (start < n && a[start] === b[start]) start++;
      while (tail < n-start && a[a.length-tail-1] === b[b.length-tail-1]) tail++;
    }
    const show = (chars, empty) => {
      if (!chars.length) return `<em>${empty}</em>`;
      if (!start && !tail) return escape(chars.join(''));
      const split = chars.length - tail;
      return escape(chars.slice(0,start).join('')) +
        '<mark>' + escape(chars.slice(start,split).join('')) + '</mark>' + escape(chars.slice(split).join(''));
    };
    return `<div class="diff">
      <div class="minus" aria-label="原文"><span class="sign" aria-hidden="true">−</span><div class="excerpt">${show(a,'在此插入')}</div></div>
      <div class="plus" aria-label="建议"><span class="sign" aria-hidden="true">+</span><div class="excerpt">${show(b,'删除这段文字')}</div></div>
    </div>`;
  }

  function card(row) {
    const {id,f} = row, raw = sources.has(id), open = contexts.has(id);
    const controls = f.status === 'pending'
      ? `<button data-action="rejected" title="保留原文 (R)">${icon('cross')}保留原文</button>
         <button data-action="accepted" class="primary" title="采纳建议 (A)">${icon('tick')}采纳</button>`
      : f.status === 'auto' ? '<span class="status">自动修正</span>'
      : `<span class="status ${f.status}">${f.status === 'accepted' ? '已采纳' : '已保留原文'}</span>
         <button data-action="pending">${icon('undo')}撤销</button>`;
    const toggle = [f.reason, f.original, f.replacement].some(s => math.test(s))
      ? `<button class="ghost source" data-action="source" aria-pressed="${raw}">${icon('code')}${raw?'预览':'源码'}</button>` : '';
    return `<article class="card${raw?' source-view':''}${id===active?' active':''}" data-row="${id}">
      <div class="row"><div class="byline"><span class="badge ${f.category}">${Review.categories[f.category]}</span>
        ${location(row)}</div><button class="ghost context-btn" data-action="context" aria-expanded="${open}">上下文${icon('down')}</button>
      </div>
      ${open ? context(row) : ''}
      <p class="reason">${escape(f.reason)}</p>
      ${diff(f,raw)}
      <div class="cardfoot">${toggle}<div class="actions">${controls}</div></div>
    </article>`;
  }

  function typeset(node, selector = '.card:not(.source-view) :is(.reason,.excerpt)') {
    if (!window.renderMathInElement) return;
    for (const part of node.querySelectorAll(selector)) {
      const text = part.textContent;
      if (!math.test(text)) continue;
      // KaTeX ignores code elements but still renders the surrounding prose.
      if (text.includes('`')) part.innerHTML = escape(text).replace(/(`+)[\s\S]*?\1/g,'<code>$&</code>');
      renderMathInElement(part, {
        delimiters:[{left:'$$', right:'$$',display:true},{left:'$', right:'$',display:false},
                    {left:'\\(', right:'\\)', display:false},{left:'\\[', right:'\\]', display:true}],
        trust:false, throwOnError:true, strict:'ignore', maxSize:20, maxExpand:500,
        errorCallback:() => {} // auto-render leaves unsupported TeX as source text
      });
    }
  }

  function renderChanges() {
    const items = rows.filter(r => Review.applied(r.f));
    $('changeCount').textContent = items.length;
    const brief = text => {
      const chars = Array.from(text.replace(/\s+/g,' '));
      return escape(chars.slice(0,46).join('') + (chars.length>46 ? '…' : ''));
    };
    function entry(row) {
      const {f,id} = row;
      return `<button class="change" data-jump="${id}" title="查看完整改动">
        <span class="place">${location(row)}</span>
        <span class="old">${brief(f.original)||'插入'}</span><span class="arrow">→</span><span class="new">${brief(f.replacement)||'删除'}</span>
      </button>`;
    }
    $('changes').innerHTML = ['auto','accepted'].map(status => {
      const list = items.filter(r => r.f.status === status);
      return list.length ? `<h3 class="group ${status}"><span>${status==='auto'?'自动修正':'已采纳'}</span>${list.length}</h3>` +
        list.map(entry).join('') : '';
    }).join('') || '<p class="muted">采纳的建议会出现在这里。</p>';
    typeset($('changes'),'.old,.new');
  }

  function empty() {
    let label, hint = '', action = '';
    if ($('query').value || $('category').value) {
      label = '没有匹配的建议';
      action = '<button data-action="clear">清除筛选</button>';
    } else if (tab === 'pending') {
      const left = rows.filter(r => r.f.status === 'pending').length;
      label = left ? '这份笔记已审完' : '审查完成';
      if (left) action = `<button data-action="all">查看剩余 ${left} 条</button>`;
      else hint = rows.some(r => Review.applied(r.f)) ? '可以导出修订版或保存决定。' : '没有需要写入修订版的改动。';
    } else label = tab === 'done' ? '还没有人工决定' : '没有自动修正';
    return `<div class="empty">${icon(action?'search':'tick')}<h2>${label}</h2>${hint}${action}</div>`;
  }

  function renderList() {
    const query = $('query').value.trim().toLowerCase(), category = $('category').value;
    const counts = {pending:0, done:0, auto:0};
    visible = rows.filter(({doc,f}) => {
      if (selected && selected !== doc.id) return false;
      if (query && ![doc.path, f.reason, f.original, f.replacement].some(t => t.toLowerCase().includes(query))) return false;
      const status = group(f);
      if (status === tab && category && category !== f.category) return false;
      counts[status]++;
      return status === tab;
    });
    $('tabs').innerHTML = Object.entries(tabNames).map(([key,name]) =>
      `<button data-tab="${key}" aria-pressed="${key===tab}">${name}<span class="num">${counts[key]}</span></button>`).join('');
    $('category').parentElement.hidden = tab === 'auto' || $('category').options.length < 2;
    $('cards').innerHTML = visible.length ? visible.slice(0,limit).map(card).join('') +
      (visible.length>limit ? `<button id="more" data-action="more">查看更多 · 剩余 ${visible.length-limit} 条</button>` : '') : empty();
    typeset($('cards'));
  }

  function resetList(clear) {
    if (clear) {
      $('query').value = '';
      $('category').value = '';
    }
    limit = pageSize;
    active = null;
    renderList();
    $('cards').scrollTop = 0;
  }

  const cardNode = id => $('cards').querySelector(`[data-row="${id}"]`);
  function highlight(id, scroll = false) {
    active = id;
    $('cards').querySelector('.active')?.classList.remove('active');
    const node = cardNode(id);
    if (!node) return;
    node.classList.add('active');
    if (scroll) node.scrollIntoView({block:'nearest'});
  }

  function jump(row) {
    if (selected && selected !== row.doc.id) selected = '';
    tab = group(row.f);
    $('query').value = $('category').value = '';
    const index = rows.filter(r => (!selected || r.doc.id===selected) && group(r.f)===tab).indexOf(row);
    limit = Math.max(pageSize,index+1);
    renderQueue();
    renderList();
    highlight(row.id, true);
  }

  function setStatus(row, status) {
    const applied = Review.applied(row.f);
    row.f.status = status;
    unsaved = true;
    save();
    if (applied !== Review.applied(row.f)) renderChanges();
  }

  function decide(row, status) {
    if (row.f.category === 'direct') return;
    history.push({row, previous:row.f.status});
    const index = visible.indexOf(row);
    setStatus(row,status);
    renderQueue();
    renderList();
    const next = visible[Math.min(index,visible.length-1)];
    highlight(next?.id, true);
  }

  function undo() {
    const last = history.pop();
    if (!last) return;
    setStatus(last.row,last.previous);
    jump(last.row);
  }

  function download(name,text,type) {
    const url = URL.createObjectURL(new Blob([text], {type:type+';charset=utf-8'}));
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }

  $('exportDecisions').onclick = () => {
    download('note-review-decisions.json', JSON.stringify({...report,exportedAt:new Date().toISOString()},null,2),'application/json');
    unsaved = false;
  };
  $('exportNotes').onclick = () => {
    const documents = [...docs.values()].map(Review.revise);
    if (documents.length === 1) {
      const file = documents[0];
      download('reviewed-'+(file.path.split(/[\\/]/).pop() || 'notes.txt'), file.content, 'text/plain');
    } else download('reviewed-notes.json', JSON.stringify({documents},null,2),'application/json');
    const n = rows.filter(r => r.f.status === 'pending').length;
    notify(`导出 ${docs.size} 份笔记${n ? '，未包含 '+n+' 条待确认建议' : '。'}`);
  };
  $('undoLast').onclick = undo;
  $('query').oninput = $('category').onchange = () => resetList(false);
  $('tabs').onclick = e => {
    const b = e.target.closest('[data-tab]');
    if (!b) return;
    tab = b.dataset.tab;
    $('category').value = '';
    resetList(false);
  };
  $('queue').onclick = e => {
    const b = e.target.closest('[data-doc]');
    if (b) selectDocument(b.dataset.doc);
  };
  $('changes').onclick = e => {
    const b = e.target.closest('[data-jump]');
    if (b) jump(rows[+b.dataset.jump]);
  };
  $('cards').onclick = e => {
    const action = e.target.closest('[data-action]')?.dataset.action;
    if (action === 'all') return selectDocument('');
    if (action === 'clear') return resetList(true);
    if (action === 'more') { limit += pageSize; return renderList(); }
    const node = e.target.closest('[data-row]');
    if (!node) return;
    const id = +node.dataset.row;
    if (!action) return highlight(id);
    if (action === 'context' || action === 'source') {
      const set = action === 'context' ? contexts : sources;
      if (set.has(id)) set.delete(id);
      else set.add(id);
      highlight(id);
      node.outerHTML = card(rows[id]);
      const updated = cardNode(id);
      typeset(updated);
      updated.querySelector(`[data-action="${action}"]`).focus({preventScroll:true});
      return;
    }
    decide(rows[id],action);
  };

  document.addEventListener('keydown', e => {
    if (!report || e.isComposing || e.altKey || e.target.matches('input,select,textarea,[contenteditable]')) return;
    const key = e.key.toLowerCase();
    if (e.ctrlKey || e.metaKey) {
      if (key === 'z' && !e.shiftKey) { e.preventDefault(); undo(); }
      return;
    }
    if (key === '/') { e.preventDefault(); return $('query').focus(); }
    if (!visible.length || e.repeat || !['j','k','a','r'].includes(key)) return;
    const box = $('cards').getBoundingClientRect();
    const onScreen = node => {
      const rect = node.getBoundingClientRect();
      return Math.min(rect.bottom,box.bottom,innerHeight) - Math.max(rect.top,box.top,0) >= 90;
    };
    const cards = [...$('cards').querySelectorAll('.card')];
    const i = cards.findIndex(node => node.classList.contains('active') && onScreen(node));
    const first = cards.findIndex(onScreen);
    if (key === 'j' || key === 'k') {
      const next = Math.max(0,Math.min(visible.length-1, i<0 ? first : i+(key==='j'?1:-1)));
      if (next >= limit) { limit += pageSize; renderList(); }
      highlight(visible[next].id,true);
    } else if (tab === 'pending') {
      const target = visible[i<0 ? first : i];
      if (target) decide(target, key === 'a' ? 'accepted' : 'rejected');
    }
  });

  document.querySelectorAll('[data-import]').forEach(b => b.onclick = () => $('import').click());
  $('import').onchange = e => {
    if (e.target.files.length) load(e.target.files[0]);
    e.target.value = '';
  };
  document.ondragover = e => {
    if (!e.dataTransfer.types.includes('Files')) return;
    e.preventDefault();
    document.body.classList.add('drag');
  };
  document.ondragleave = e => { if (!e.relatedTarget) document.body.classList.remove('drag'); };
  document.ondrop = e => {
    e.preventDefault();
    document.body.classList.remove('drag');
    if (e.dataTransfer.files.length) load(e.dataTransfer.files[0]);
  };

  if ($('demo')) $('demo').onclick = () => load();
  else load();
})();
