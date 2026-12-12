'use strict';

/* 证据工作台前端：只渲染服务端派生视图；不维护第二份状态。
   所有动态文本走 textContent，不拼 innerHTML。 */

const $ = (sel, root = document) => root.querySelector(sel);

function h(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'class') node.className = value;
    else if (key === 'text') node.textContent = value;
    else if (key === 'href') node.setAttribute('href', value);
    else if (key === 'type') node.setAttribute('type', value);
    else if (key.startsWith('on') && typeof value === 'function') node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? '' : String(value));
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    node.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return node;
}

const KIND = {
  done: 'ok', ready: 'info', in_progress: 'warn', gated: 'warn',
  blocked: 'bad', stale: 'warn', failed: 'bad', unknown: '', ok: 'ok', missing: 'bad',
  PASS: 'ok', FAIL: 'bad', TIMEOUT: 'warn', not_run: '',
  'script-verified': 'ok', 'simulation-only': 'warn', 'not-yet': '',
  'human-accepted': 'ok', 'runtime-verified': 'ok',
};

function pill(label, kind, withDot = true) {
  const cls = 'pill ' + (KIND[kind] ?? kind ?? '');
  return h('span', { class: cls }, withDot ? h('span', { class: 'dot ' + (KIND[kind] ?? '') }) : null, label);
}

function card(title, sub, ...body) {
  return h('section', { class: 'card' },
    h('div', { class: 'card-head' }, h('div', {}, h('h2', { text: title }), sub ? h('p', { class: 'sub', text: sub }) : null)),
    ...body);
}

function metric(value, label) {
  return h('div', { class: 'metric' }, h('strong', { text: String(value ?? '—') }), h('span', { text: label }));
}

function row(title, sub, side) {
  return h('div', { class: 'row' },
    h('div', { class: 'row-main' }, h('div', { class: 'row-title', text: title }), sub ? h('div', { class: 'row-sub', text: sub }) : null),
    side ? h('div', { class: 'row-side' }, side) : null);
}

function fmt(value) {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

function evidencePill(level) {
  const map = { PROVEN: 'ok', TESTED: 'ok', ARTIFACT: 'info', RUNTIME: 'ok', HUMAN: 'ok', DECLARED: 'warn', NOT_YET: '' };
  return pill(level || 'NOT_YET', map[level] ?? '');
}

async function api(path, options) {
  const response = await fetch(path, { headers: { Accept: 'application/json' }, ...options });
  let payload = null;
  try { payload = await response.json(); } catch (error) { payload = null; }
  if (!response.ok) {
    const message = payload?.error?.message || `请求失败（HTTP ${response.status}）`;
    throw new Error(message);
  }
  return payload;
}

function fail(root, error) {
  root.replaceChildren(h('div', { class: 'error-box' }, '读取失败：' + error.message,
    h('div', { style: 'margin-top:6px;color:var(--muted)' }, '请核对本次测试的工作台快照。')));
}

function sectionHead(title, caption) {
  return h('div', { class: 'section-head' }, h('h2', { text: title }), caption ? h('span', { class: 'caption', text: caption }) : null);
}

function relativeDate(iso) {
  if (!iso) return null;
  return String(iso).slice(0, 10);
}


function sourceDigest(source) {
  const value = source.source_sha256 ?? source.sha256;
  return typeof value === 'string' && /^[a-f0-9]{64}$/.test(value) ? value : null;
}

function versionDetails(view, project) {
  const release = project.release || {};
  const fields = {pcb: 'PCB', cad: 'CAD', fw: '固件', bom: 'BOM'};
  const rows = Object.values(project.sources || {}).filter((source) => source?.source).map((source) => {
    const matches = (view.documents || []).filter((doc) => doc.path === source.source);
    const doc = matches.length === 1 ? matches[0] : null;
    const digest = sourceDigest(source);
    const link = doc && digest ? h('a', {
      href: './documents/' + encodeURIComponent(doc.id) + '?sha256=' + digest,
      text: (doc.name || doc.id) + ' · 打开原文',
    }) : null;
    return h('li', {}, link || h('span', { text: source.source }),
      link ? null : h('span', { class: 'sub', text: !digest ? ' · 缺少摘要' : matches.length ? ' · 对应多份资料' : ' · 未登记原文入口' }),
      digest ? h('code', { text: 'SHA-256 ' + digest }) : null);
  });
  return h('div', { class: 'edition' },
    h('dl', {}, Object.entries(fields).map(([key, label]) =>
      h('div', {}, h('dt', { text: label }), h('dd', { text: release.tuple?.[key] ?? '未登记' })))),
    h('details', {},
      h('summary', { text: '核对版本与来源资料' }),
      release.manifest_stale ? h('p', { class: 'notice', text: '清单已变化，需重新核对。' }) : null,
      h('code', { text: '发布摘要  ' + (release.release_hash || '未登记') }),
      h('code', { text: '清单摘要  ' + (release.manifest_hash || '未登记') }),
      h('code', { text: '来源提交  ' + (release.source_commit || '未登记') }),
      rows.length ? h('ul', {}, rows) : h('p', { class: 'empty', text: '本项目尚未登记来源。' })));
}

function freshness(stale) {
  return stale === true ? pill('已过期', 'stale') : stale === false ? pill('生成时未过期', 'info') : pill('时效未知', 'warn');
}

function showTables(root, parts) {
  root.replaceChildren(...parts);
  // 窄屏逐行显示，沿用当前表头，不维护第二份列名。
  for (const table of root.querySelectorAll('.table')) {
    const headers = table.querySelectorAll('th');
    for (const row of table.tBodies[0].rows) {
      Array.from(row.cells).forEach((cell, i) => cell.dataset.label = headers[i].textContent);
    }
  }
}

function renderProject(view, root) {
  const id = new URLSearchParams(location.search).get('id') ?? view.projects?.[0]?.id;
  const project = (view.projects || []).find((p) => p.id === id);
  if (!project) {
    root.replaceChildren(h('div', { class: 'error-box', text: '项目不在工作台清单中：' + id }));
    return;
  }
  const meta = project.presentation || {};
  const traceHref = './verify.html#' + encodeURIComponent(project.id);
  $('.nav a[href="./verify.html"]').href = traceHref;
  const parts = [];
  parts.push(h('div', { class: 'page-head' },
    h('div', { class: 'eyebrow' }, meta.category || '项目'),
    h('h1', { text: project.title }),
    h('p', { class: 'lede', text: meta.tagline || '' }),
    h('div', { style: 'display:flex;gap:8px;flex-wrap:wrap;margin-top:12px' },
      project.state ? pill(project.state, project.state) : null,
      h('a', { class: 'btn small', href: traceHref, text: view.verify?.[id]?.entries?.length ? '查看追溯链 →' : '查看验证范围 →' }))));

  const release = project.release || {};
  const proof = project.proof || {};
  const artifacts = project.artifacts || {};

  parts.push(card('制作版本与证据', '快照生成于 ' + (view.generated_at || '未知时间'),
    versionDetails(view, project),
    h('div', { class: 'metric-row' },
      metric(release.tuple_complete, '已登记版本段'),
      metric(artifacts.bound?.value, '绑定工件'),
      metric(artifacts.not_yet?.value, '待产出'),
      metric(artifacts.drift_count?.value, '证据差异')),
    h('table', { class: 'table', style: 'margin-top:16px' },
      h('thead', {}, h('tr', {}, h('th', { text: '字段' }), h('th', { text: '实际值' }), h('th', { text: '来源' }), h('th', { text: '时间' }), h('th', { text: '证据' }), h('th', { text: '时效' }))),
      h('tbody', {},
        proof.currency_basis ? rowFor('定理数', proof.theorem_count) : null,
        proof.currency_basis ? rowFor('验证结果', proof.result) : null,
        rowFor('违规项', proof.violations)))));

  const records = project.product_records || {};
  const titles = {
    eda_workspace: 'EDA 工程登记', ai_voice: 'AI 语音原型', print_entry: '打印入口',
    physical_netlist: '物理网表（焊盘级）', selection: '逐位号选型表', pad_map: '物理焊盘映射',
    formal_candidate: '正式库器件替换（候选工程）', dual_path: 'EDA 双路径记录',
    slicing: '切片记录', voice: 'AI 语音试听',
  };
  const recordRows = Object.entries(titles).filter(([key]) => records[key]).map(([key, title]) => {
    const item = records[key];
    let badge = evidencePill(item.evidence);
    if (item.stale === true) badge = freshness(true);
    else if (item.evidence !== 'NOT_YET') {
      if (!item.source || !sourceDigest(item)) badge = pill('缺少版本依据', 'warn');
      else if (item.stale !== false) badge = freshness(null);
    }
    return row(title, item.detail, badge);
  });
  if (records.eda_lease) {
    const state = records.eda_lease.value?.state;
    const labels = { held: '写入中', free: '空闲', released: '已释放', stale: '已过期' };
    recordRows.push(row('工程写入租约', '仅反映快照生成时的状态',
      pill(labels[state] || '未知', state === 'free' || state === 'released' ? 'info' : 'warn')));
  }
  if (recordRows.length) {
    parts.push(h('div', { class: 'section' }, sectionHead('产品记录', '保留原摘要，缺少版本依据时需复核'),
      card('', '', h('div', { class: 'list' }, ...recordRows))));
  }

  const receipts = project.checks?.receipts || {};
  const receiptRows = Object.entries(receipts).map(([name, item]) => h('tr', {},
    h('td', { text: name }),
    h('td', {}, pill(item.value || '未知', item.stale === false ? item.value : 'warn')),
    h('td', { text: fmt(item.detail) }),
    h('td', { class: 'num', text: relativeDate(item.as_of) || '—' }),
    h('td', {}, freshness(item.stale))));
  parts.push(h('div', { class: 'section', id: 'receipts' }, sectionHead('检查回执', '结果保留原记录，过期或时效未知时需复核'),
    card('', '', receiptRows.length
      ? h('table', { class: 'table' }, h('thead', {}, h('tr', {},
        h('th', { text: '检查' }), h('th', { text: '结果' }), h('th', { text: '说明' }), h('th', { text: '时间' }), h('th', { text: '有效性' }))),
        h('tbody', {}, ...receiptRows))
      : h('p', { class: 'empty', text: '本项目尚无检查回执。请核对登记的检查项。' }))));

  showTables(root, parts);
  if (location.hash === '#receipts') $('#receipts').scrollIntoView();
}

function rowFor(label, derived) {
  if (!derived) return h('tr', {}, h('td', { text: label }), h('td', { text: '—' }), h('td', { text: '' }), h('td', { text: '' }), h('td', { text: '' }), h('td', { text: '' }));
  return h('tr', {},
    h('td', { text: label }),
    h('td', {}, h('strong', { text: fmt(derived.value) })),
    h('td', { class: 'mono', text: derived.source || '—' }),
    h('td', { class: 'num', text: relativeDate(derived.as_of) || '—' }),
    h('td', {}, derived.stale === false ? evidencePill(derived.evidence) : pill(derived.evidence || '未知', 'warn')),
    h('td', {}, derived.evidence === 'NOT_YET' ? '—' : freshness(derived.stale)));
}

/* ---------------- verify ---------------- */

const traceLabels = {
  stale: '已过期', unknown: '未知', 'n/a': '不适用', missing: '缺失', failed: '失败',
  'not-yet': '尚未验证', 'simulation-only': '仅模拟', 'script-verified': '脚本验证',
  'human-accepted': '人工验收', 'runtime-verified': '运行验证',
};

function chainStep(label, value, status) {
  return h('div', { class: 'chain-step' },
    h('div', { class: 'chain-label', text: label }),
    h('div', { class: 'chain-value' }, value),
    pill(traceLabels[status] || status || '未知', status || 'unknown'));
}

function renderVerify(view, root) {
  const projects = view.projects || [];
  const id = location.hash.slice(1) || projects.find((p) => view.verify?.[p.id])?.id;
  const project = projects.find((p) => p.id === id);
  const block = project && view.verify?.[id];
  $('h1').textContent = project?.title || '请选择项目';
  const parts = [h('nav', { class: 'project-links', 'aria-label': '选择验证项目' },
    projects.map((p) => h('a', { class: 'btn small', 'aria-current': p.id === id ? 'page' : null,
      href: '#' + encodeURIComponent(p.id), text: p.title })))];
  if (!project) {
    root.replaceChildren(...parts, h('p', { class: 'notice', text: '未找到对应项目，请从清单中重新选择。' }));
    return;
  }
  const back = './project.html?id=' + encodeURIComponent(id);
  $('.nav a[aria-current]').href = '#' + encodeURIComponent(id);
  parts.push(h('p', { class: 'trace-back' },
    h('a', { href: back + '#receipts', text: '查看本项目检查回执 →' }),
    h('span', { text: '快照生成于 ' + (view.generated_at || '未知时间') })));
  parts.push(versionDetails(view, project));
  if (!block?.entries?.length) {
    const reason = block?.error ? '追溯数据不完整，请核对来源并重建视图。' : '本项目暂无追溯条目，请查看检查回执或选择其他项目。';
    root.replaceChildren(...parts, h('p', { class: 'notice', text: reason }));
    return;
  }
  const s = block.summary || {};
  parts.push(h('div', { class: 'metric-row trace-counts' },
    metric(s.total, '追溯条目'), metric(s.script_verified, '脚本验证'),
    metric(s.simulation_only, '仅模拟'), metric(s.runtime_verified, '运行验证'),
    metric(s.human_accepted, '人工验收'), metric(s.not_yet, '尚未验证'), metric(s.unknown, '未知')));

  for (const entry of block.entries || []) {
    const layers = entry.layers;
    const chain = h('div', { class: 'chain' });
    chain.append(chainStep('Spec', entry.layers.spec.map((s) => s.id).join('、') || '—',
      layers.spec.length && layers.spec.every((s) => s.status === 'ok') ? 'ok' : 'missing'));
    const model = layers.model;
    const mapping = [model.module || (model.theorems.length ? '仅核对报告' : ''), ...model.theorems];
    if (model.missing?.length) mapping.push('无法确认归属 · ' + model.missing.join('、'));
    if (model.status === 'unknown') mapping.push('旧记录缺少归属依据，请重建视图');
    chain.append(chainStep('Model', mapping.filter(Boolean).join(' · ') || '无模型（纯实现层）', model.status));
    const proof = layers.proof;
    const reportNote = proof.status === 'unknown' && !proof.report_bound ? '报告归属未知 · ' : '报告记录 · ';
    chain.append(chainStep('Proof', proof.status === 'n/a' ? '无对应定理' :
      (proof.status === 'ok' ? '' : reportNote) + (proof.result || '—') + ' · ' + (proof.as_of || '—'), proof.status));
    chain.append(chainStep('Implementation', layers.implementation.map((i) => i.path).join('、') || '—',
      layers.implementation.length && layers.implementation.every((i) => i.status === 'ok') ? 'ok' : 'missing'));
    chain.append(chainStep('Artifact', layers.artifact.map((a) => a.path + (a.manifest ? ` [${a.manifest}]` : '')).join('、') || '—',
      layers.artifact.length && layers.artifact.every((a) => a.status === 'ok' && a.manifest !== 'NOT_YET') ? 'ok' : 'missing'));
    const run = layers.runtime;
    const runtimeStatus = run.status === 'NOT_YET' ? 'not-yet' :
      run.receipt_stale === true ? 'stale' :
      run.receipt_status === 'FAIL' ? 'FAIL' :
      run.status === 'HUMAN' ? 'n/a' : entry.conclusion;
    chain.append(chainStep('Runtime',
      [run.status, run.receipt, run.receipt_status, run.reason, run.note].filter(Boolean).join(' · '),
      runtimeStatus));
    if (layers.human) {
      chain.append(chainStep('Human', layers.human.title + ' · ' + (layers.human.reason || ''),
        layers.human.closed ? 'ok' : 'warn'));
    }
    parts.push(card(entry.id + ' · ' + entry.claim, null,
      h('div', { style: 'display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px' },
        pill(traceLabels[entry.conclusion] || entry.conclusion, entry.conclusion)),
      chain));
  }

  showTables(root, parts);
}

/* ---------------- boot ---------------- */

(async function boot() {
  const page = document.body.dataset.page;
  const root = $('#root');
  let view;
  try {
    view = await api('/api/workbench');
  } catch (error) {
    fail(root, error);
    return;
  }
  if ($('#generated')) $('#generated').textContent = '生成于 ' + (view.generated_at || '—');
  try {
    if (page === 'project') renderProject(view, root);
    else if (page === 'verify') {
      renderVerify(view, root);
      window.addEventListener('hashchange', () => {
        const switching = document.activeElement.closest('.project-links');
        renderVerify(view, root);
        if (switching) $('.project-links [aria-current]')?.focus();
      });
    }
    else root.replaceChildren(h('p', { class: 'empty', text: '未知页面。' }));
  } catch (error) {
    fail(root, error);
  }
})();
