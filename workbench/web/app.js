'use strict';

/* 工作台 V2 前端：只渲染服务端派生视图；不维护第二份状态。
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
    h('div', { style: 'margin-top:6px;color:var(--muted)' }, '确认 8135 服务正在运行，并已执行 python3 workbench/build_data.py。')));
}

function toast(message, isError = false) {
  const node = h('div', { class: 'toast' + (isError ? ' err' : ''), role: 'status', text: message });
  document.body.append(node);
  setTimeout(() => node.remove(), 3600);
}

function sectionHead(title, caption) {
  return h('div', { class: 'section-head' }, h('h2', { text: title }), caption ? h('span', { class: 'caption', text: caption }) : null);
}

function relativeDate(iso) {
  if (!iso) return null;
  return String(iso).slice(0, 10);
}

/* ---------------- home ---------------- */

function renderHome(view, root) {
  const home = view.home || {};
  const parts = [];

  const milestone = home.milestone;
  if (milestone) {
    parts.push(card('下一里程碑',
      milestone.kind === 'gate' ? '等待人工选择；不影响可并行的电子准备' : '由任务 DAG 与真实回执推导',
      h('div', { class: 'milestone' },
        h('div', { class: 'label', text: (milestone.project || '') + (milestone.id ? ' · ' + milestone.id : '') }),
        h('p', { text: milestone.title || '—' }),
        h('div', { class: 'why', text: milestone.acceptance || (milestone.reasons || []).join('；') || '' }))));
  }

  const deliverables = h('div', { class: 'grid grid-2' });
  for (const group of home.deliverables || []) {
    const project = (view.projects || []).find((p) => p.id === group.project);
    deliverables.append(card(project ? project.title : group.project, '数字来自真实工件与回执',
      h('div', { class: 'metric-row' }, ...(group.items || []).map((item) =>
        h('div', {}, metric(item.value, item.label), h('div', { style: 'margin-top:6px' }, evidencePill(item.evidence)))))));
  }

  const decisions = h('div', {});
  const pending = home.pending_decisions || [];
  if (!pending.length) decisions.append(h('p', { class: 'empty', text: '当前没有待决策事项。' }));
  for (const item of pending.slice(0, 4)) {
    decisions.append(h('div', { class: 'decision' },
      h('div', { class: 'row-title', text: item.title }),
      h('div', { class: 'why', text: item.why }),
      h('div', { class: 'impact' }, ...(item.impact || []).map((id) => h('span', { class: 'tag', text: id }))),
      h('div', { style: 'margin-top:10px;display:flex;gap:8px;align-items:center;flex-wrap:wrap' },
        pill('等待你的选择', 'warn'),
        h('a', { class: 'btn small', href: './decisions.html#' + item.gate, text: '去选择 →' }))));
  }
  if (pending.length > 4) {
    decisions.append(h('p', { class: 'sub', style: 'margin-top:10px' },
      h('a', { href: './decisions.html', text: `还有 ${pending.length - 4} 项 →` })));
  }

  const tasks = h('div', {});
  const agentTasks = home.agent_tasks || [];
  if (!agentTasks.length) tasks.append(h('p', { class: 'empty', text: '当前没有可立即执行的任务（依赖或门禁未满足）。' }));
  for (const task of agentTasks) {
    tasks.append(row(task.id + ' · ' + task.title,
      '通道 ' + task.lane + ' · 环境 ' + task.environment + ' · ' + task.acceptance,
      ...[task.status ? pill(task.status, task.status) : null,
          pill(task.owner === 'human' ? '需人执行' : 'Agent 可执行', task.owner === 'human' ? 'warn' : 'info')]));
  }

  parts.push(h('div', { class: 'grid grid-2' },
    card('待你决策', `${pending.length} 项`, decisions),
    card('Agent 可执行', `${agentTasks.length} 项可并行`, tasks)));

  const humanActions = home.human_actions || [];
  if (humanActions.length) {
    const actionNodes = humanActions.map((action) => h('div', { class: 'decision' },
      h('div', { class: 'row-title', text: action.title }),
      h('div', { class: 'why', text: action.why }),
      h('ol', { style: 'margin:8px 0 0 18px;padding:0;font-size:13.5px;line-height:1.75;color:var(--muted)' },
        ...action.steps.map((step) => h('li', { text: step }))),
      h('div', { class: 'row-sub', style: 'margin-top:8px' },
        h('strong', { text: '预期产物：' }), action.expected),
      h('div', { class: 'row-sub' }, h('strong', { text: '完成判据：' }), action.acceptance)));
    parts.push(h('div', { class: 'section' }, sectionHead('需要你执行', '按步骤操作；完成后在本页记录回执'),
      ...actionNodes));
  }

  const blockers = home.blockers || [];
  if (blockers.length) {
    parts.push(card('阻塞项（全部派生）', `${blockers.length} 项`,
      h('div', { class: 'list' }, ...blockers.slice(0, 10).map((item) =>
        row(item.project + ' · ' + item.kind, item.reason)))));
  }

  parts.push(h('div', { class: 'section', id: 'projects' }, sectionHead('项目', '只有经过两个真实项目采用的共性才进入内核'),
    h('div', { class: 'grid grid-2' }, ...(view.projects || []).map((project) => {
      const meta = project.presentation || {};
      return card(project.title, meta.tagline,
        h('div', { style: 'display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px' },
          pill(project.state, project.state), pill(project.kind, 'info')),
        h('p', { class: 'sub', text: project.state_detail }),
        h('div', { class: 'metric-row', style: 'margin:14px 0' },
          metric(project.proof?.theorem_count?.value ?? 0, '定理'),
          metric(project.artifacts?.bound?.value ?? 0, '绑定工件'),
          metric(project.release?.tuple_complete ?? 0, '四元组段')),
        h('div', { style: 'display:flex;gap:8px;flex-wrap:wrap' },
          h('a', { class: 'btn small primary', href: `./project.html?id=${encodeURIComponent(project.id)}`, text: '打开项目' }),
          project.id === 'christmas-buddy' ? h('a', { class: 'btn small', href: './verify.html', text: '验证中心' }) : null));
    }))));

  const legacy = view.legacy || [];
  if (legacy.length) {
    parts.push(h('div', { class: 'section' }, sectionHead('其他项目（未接入内核）', '不展示手工维护的状态'),
      card('', '', h('div', { class: 'list' }, ...legacy.map((item) => row(item.name, item.note,
        item.doc ? h('a', { class: 'btn small', href: `./documents/${item.doc}`, text: '文档' })
          : h('a', { class: 'btn small', href: item.url, text: '站点' })))))));
  }

  root.replaceChildren(...parts);
}

/* ---------------- project ---------------- */

function renderProject(view, root) {
  const id = new URLSearchParams(location.search).get('id') || 'christmas-buddy';
  const project = (view.projects || []).find((p) => p.id === id);
  if (!project) {
    root.replaceChildren(h('div', { class: 'error-box', text: '项目不在工作台清单中：' + id }));
    return;
  }
  const meta = project.presentation || {};
  const parts = [];
  parts.push(h('div', { class: 'page-head' },
    h('div', { class: 'eyebrow' }, meta.category || '项目'),
    h('h1', { text: project.title }),
    h('p', { class: 'lede', text: meta.tagline || '' }),
    h('div', { style: 'display:flex;gap:8px;flex-wrap:wrap;margin-top:12px' },
      pill(project.state, project.state), pill(project.kind, 'info'),
      project.release?.approval_state ? pill('批准：' + fmt(project.release.approval_state.value), project.release.approval_state.value === 'APPROVED' ? 'ok' : 'warn') : null,
      h('a', { class: 'btn small', href: `./verify.html#${project.id}`, text: '追溯链 →' }))));

  const release = project.release || {};
  const proof = project.proof || {};
  const artifacts = project.artifacts || {};

  parts.push(card('版本与证据', '全部字段带来源；手工维护的数量已被禁止',
    h('div', { class: 'metric-row' },
      metric(release.tuple_complete ?? 0, '四元组已完成段'),
      metric(artifacts.bound?.value ?? 0, 'BOUND 工件'),
      metric(artifacts.not_yet?.value ?? 0, '显式 NOT_YET'),
      metric(proof.theorem_count?.value ?? 0, 'Lean 定理'),
      metric(artifacts.drift_count?.value ?? 0, 'Manifest 漂移')),
    h('table', { class: 'table', style: 'margin-top:16px' },
      h('thead', {}, h('tr', {}, h('th', { text: '字段' }), h('th', { text: '实际值' }), h('th', { text: '来源' }), h('th', { text: '时间' }), h('th', { text: '证据' }), h('th', { text: '过期' }))),
      h('tbody', {},
        rowFor('批准状态', release.approval_state),
        rowFor('冻结注册表', release.frozen_registry),
        rowFor('批准记录', release.approval_records),
        rowFor('定理数', proof.theorem_count),
        rowFor('验证结果', proof.result),
        rowFor('ERC 错误', project.eda?.netlist_erc_errors)))));

  const manufacturing = release.manufacturing || {};
  parts.push(card('制造资格', '唯一权威：M5 验证器（m5_manifest.py）；工作台不自设第二套规则',
    h('div', { style: 'display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px' },
      pill(manufacturing.available === false ? '验证器不可用（HOLD）' :
        (manufacturing.authorized ? '发布批准成立' : '未获发布批准'),
        manufacturing.available === false ? 'bad' : (manufacturing.authorized ? 'ok' : 'warn')),
      pill('允许下单：' + (manufacturing.order_entry ? '是' : '否'), manufacturing.order_entry ? 'ok' : 'warn'),
      pill('允许首次通电：' + (manufacturing.power_on_allowed ? '是' : '否'),
        manufacturing.power_on_allowed ? 'ok' : 'warn')),
    manufacturing.reasons?.length
      ? h('div', { class: 'list' }, ...manufacturing.reasons.map((reason) => row(reason)))
      : h('p', { class: 'sub', text: '结构条件已满足；仍需人工门禁回执。' })));

  // 七态阶梯（A2）：存在→验证→冻结→批准→下单→通电→实测，任何状态不得互相冒充
  const ladder = project.ladder || {};
  const ladderNames = {
    artifacts_exist: '1 工件存在', verification_passed: '2 验证通过', frozen: '3 候选冻结',
    approved: '4 发布批准', order_allowed: '5 允许下单（结构）', power_on_allowed: '6 允许首次通电',
    power_on_observed: '7 实际通电观察',
  };
  const ladderRows = Object.entries(ladderNames).map(([key, label]) => {
    const step = ladder[key];
    if (!step) return null;
    const detail = Array.isArray(step.detail) ? step.detail.join('；')
      : (typeof step.detail === 'string' ? step.detail : JSON.stringify(step.detail));
    return row(label, step.basis + ' · ' + detail,
      pill(step.value ? '是' : '否', step.value ? 'ok' : 'warn'));
  }).filter(Boolean);
  if (ladderRows.length) {
    parts.push(card('七态阶梯', 'M5 权威验证入口逐态推导；状态不得互相冒充', h('div', { class: 'list' }, ...ladderRows)));
  }

  // PR #44 产品记录（DECLARED/RUNTIME）：EDA 工程 / AI 语音 / 打印入口
  const records = project.product_records || {};
  const recordRows = [
    records.eda_workspace ? row('EDA 工程登记', records.eda_workspace.detail || '', evidencePill('DECLARED')) : null,
    records.ai_voice ? row('AI 语音原型', records.ai_voice.detail || '', evidencePill(records.ai_voice.evidence)) : null,
    records.print_entry ? row('打印入口', records.print_entry.detail || '', evidencePill('DECLARED')) : null,
    records.eda_lease ? row('工程写入责任人（租约）', records.eda_lease.detail || '',
      pill(records.eda_lease.value?.state === 'held' ? '写入中' : '空闲',
           records.eda_lease.value?.state === 'held' ? 'warn' : 'ok')) : null,
    records.physical_netlist ? row('物理网表（焊盘级）', records.physical_netlist.detail || '',
      evidencePill('TESTED')) : null,
    records.selection ? row('逐位号选型表', records.selection.detail || '', evidencePill('TESTED')) : null,
    records.pad_map ? row('物理焊盘映射', records.pad_map.detail || '', evidencePill('TESTED')) : null,
    records.formal_candidate ? row('正式库器件替换（候选工程）', records.formal_candidate.detail || '',
      evidencePill('TESTED')) : null,
    records.dual_path ? row('EDA 双路径可复现', records.dual_path.detail || '', evidencePill('TESTED')) : null,
    records.slicing ? row('真实切片（BambuStudio）', records.slicing.detail || '', evidencePill('RUNTIME')) : null,
    records.voice ? row('AI 语音试听', records.voice.detail || '', evidencePill('RUNTIME')) : null,
  ].filter(Boolean);
  if (recordRows.length) {
    parts.push(h('div', { class: 'section' }, sectionHead('产品线与证据入口（Phase 5）', '工作台只登记与展示，不冒充完成'),
      card('', '', h('div', { class: 'list' }, ...recordRows))));
  }

  if (project.id === 'christmas-buddy' && view.dag?.['christmas-buddy']) {
    const dag = view.dag['christmas-buddy'];
    const lanes = h('div', { class: 'lanes' });
    for (const [lane, ids] of Object.entries(dag.lanes || {})) {
      const items = ids.map((tid) => {
        const node = dag.nodes[tid];
        return h('div', { class: 'task ' + node.status },
          h('div', { class: 'tid', text: tid }),
          h('div', { class: 'tname', text: node.title }),
          h('div', { style: 'margin-top:5px' }, pill(node.status, node.status)),
          node.reasons?.length ? h('div', { class: 'treason', text: node.reasons.join('；') }) : null);
      });
      lanes.append(h('div', { class: 'lane' },
        h('div', { class: 'lane-head' }, h('h3', { text: lane }), h('span', { class: 'tag', text: String(ids.length) })),
        ...items));
    }
    parts.push(h('div', { class: 'section' }, sectionHead('任务 DAG', `${dag.summary.done} 完成 / ${dag.summary.ready} 可执行 / ${dag.summary.blocked} 等待`), lanes));
  }

  const receipts = project.checks?.receipts || {};
  const receiptRows = Object.entries(receipts).map(([name, item]) => h('tr', {},
    h('td', { text: name }),
    h('td', {}, pill(item.value, item.value)),
    h('td', { class: 'num', text: fmt(item.detail) }),
    h('td', { class: 'num', text: relativeDate(item.as_of) || '—' }),
    h('td', {}, item.stale ? pill('已过期', 'stale') : pill('当前', 'ok'))));
  parts.push(h('div', { class: 'section' }, sectionHead('检查回执', '数量来自真实输出，不手工填写'),
    card('', '', receiptRows.length
      ? h('table', { class: 'table' }, h('thead', {}, h('tr', {},
        h('th', { text: '检查' }), h('th', { text: '结果' }), h('th', { text: '规模' }), h('th', { text: '时间' }), h('th', { text: '有效性' }))),
        h('tbody', {}, ...receiptRows))
      : h('p', { class: 'empty', text: '尚无回执。运行 python3 workbench/run_check.py christmas-buddy all 生成。' }))));

  const env = view.environment || {};
  const envRows = (env.checks || []).map((item) => h('tr', {},
    h('td', { text: item.label }),
    h('td', { class: 'mono', text: item.required || '—' }),
    h('td', { class: 'mono', text: item.found || '—' }),
    h('td', { text: item.purpose || '' }),
    h('td', {}, pill(item.satisfied ? '满足' : (item.status || 'unknown'),
                     item.satisfied ? 'ok' : 'warn'))));
  const envTable = h('table', { class: 'table' },
    h('thead', {}, h('tr', {}, ...['组件', '要求', '实际', '用途', '状态'].map((t) => h('th', { text: t })))),
    h('tbody', {}, ...envRows));
  parts.push(h('div', { class: 'section' },
    sectionHead('环境合同与探针', env.probe?.checked_at || '未运行'),
    card('', '', envTable)));

  root.replaceChildren(...parts);
}

function rowFor(label, derived) {
  if (!derived) return h('tr', {}, h('td', { text: label }), h('td', { text: '—' }), h('td', { text: '' }), h('td', { text: '' }), h('td', { text: '' }), h('td', { text: '' }));
  return h('tr', {},
    h('td', { text: label }),
    h('td', {}, h('strong', { text: fmt(derived.value) })),
    h('td', { class: 'mono', text: derived.source || '—' }),
    h('td', { class: 'num', text: relativeDate(derived.as_of) || '—' }),
    h('td', {}, evidencePill(derived.evidence)),
    h('td', {}, derived.stale ? pill('是', 'stale') : pill('否', 'ok')));
}

/* ---------------- verify ---------------- */

function chainStep(label, value, status) {
  return h('div', { class: 'chain-step' },
    h('div', { class: 'chain-label', text: label }),
    h('div', { class: 'chain-value' }, value),
    pill(status || '', status || ''));
}

function renderVerify(view, root) {
  const block = view.verify?.['christmas-buddy'];
  const parts = [];
  if (!block) {
    parts.push(h('div', { class: 'error-box', text: '追溯文件缺失或不可解析。' }));
  } else {
    const s = block.summary || {};
    parts.push(h('div', { class: 'grid grid-3', style: 'margin-bottom:18px' },
      card('追溯条目', 'Spec → Human', metric(s.total, '条')),
      card('尚未到实物层', '不冒充已验证', metric((s['not_yet'] || 0) + (s.simulation_only || 0), '条')),
      card('脚本/人工已证', '可复核回执', metric((s.script_verified || 0) + (s.human_accepted || 0) + (s.runtime_verified || 0), '条'))));

    for (const entry of block.entries || []) {
      const layers = entry.layers;
      const chain = h('div', { class: 'chain' });
      chain.append(chainStep('Spec', entry.layers.spec.map((s) => s.id).join('、') || '—',
        layers.spec.every((s) => s.status === 'ok') ? 'ok' : 'missing'));
      chain.append(chainStep('Model',
        (layers.model.module || '无模型（纯实现层）') + (layers.model.theorems.length ? ` · ${layers.model.theorems.length} 定理` : ''),
        layers.model.status));
      chain.append(chainStep('Proof', (layers.proof.result || '—') + ' · ' + (layers.proof.as_of || ''), layers.proof.status));
      chain.append(chainStep('Implementation', layers.implementation.map((i) => i.path).join('、') || '—',
        layers.implementation.every((i) => i.status === 'ok') ? 'ok' : 'missing'));
      chain.append(chainStep('Artifact', layers.artifact.map((a) => a.path + (a.manifest ? ` [${a.manifest}]` : '')).join('、') || '—',
        layers.artifact.every((a) => a.status === 'ok') ? 'ok' : 'missing'));
      chain.append(chainStep('Runtime',
        layers.runtime.status + (layers.runtime.receipt ? ` · ${layers.runtime.receipt}` : '') +
        (layers.runtime.reason ? ' · ' + layers.runtime.reason : '') +
        (layers.runtime.note ? ' · ' + layers.runtime.note : ''),
        layers.runtime.status === 'NOT_YET' ? 'not-yet' : (layers.runtime.receipt_status || 'ok')));
      if (layers.human) {
        chain.append(chainStep('Human', layers.human.title + ' · ' + (layers.human.reason || ''),
          layers.human.closed ? 'ok' : 'warn'));
      }
      parts.push(card(entry.id + ' · ' + entry.claim, null,
        h('div', { style: 'display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px' },
          pill(entry.conclusion, entry.conclusion)),
        chain));
    }
  }

  const lessons = view.lessons?.lessons || [];
  if (lessons.length) {
    parts.push(h('div', { class: 'section' }, sectionHead('工程经验库', '机器可读；每条绑定真实提交与回归测试'),
      card('', '', h('div', { class: 'list' }, ...lessons.map((lesson) => h('details', { style: 'border-bottom:1px solid var(--soft);padding:10px 0' },
        h('summary', { style: 'cursor:pointer' },
          h('strong', { text: lesson.id + ' · ' + lesson.topic }),
          ' ', pill(lesson.primitive_candidate ? '通用原语候选' : '领域专用', lesson.primitive_candidate ? 'ok' : 'info')),
        h('div', { class: 'row-sub', style: 'margin-top:8px' }, h('strong', { text: '根因：' }), lesson.root_cause),
        h('div', { class: 'row-sub' }, h('strong', { text: '修复：' }), lesson.fix),
        h('div', { class: 'row-sub' }, h('strong', { text: '预防规则：' }), lesson.preventing_rule || lesson.prevention_rule),
        h('div', { class: 'row-sub' }, h('strong', { text: '回归：' }), (lesson.regression?.tests || []).join('、') || '—')))))));
  }

  const env = view.environment || {};
  const envRows = (env.checks || []).map((item) => h('tr', {},
    h('td', { text: item.label }),
    h('td', { class: 'mono', text: item.required || '—' }),
    h('td', { class: 'mono', text: item.found || '—' }),
    h('td', { text: item.purpose || '' }),
    h('td', {}, pill(item.satisfied ? '满足' : (item.status || 'unknown'),
                     item.satisfied ? 'ok' : 'warn'))));
  const envTable = h('table', { class: 'table' },
    h('thead', {}, h('tr', {}, ...['组件', '要求', '实际', '用途', '状态'].map((t) => h('th', { text: t })))),
    h('tbody', {}, ...envRows));
  parts.push(h('div', { class: 'section' },
    sectionHead('环境合同与探针', env.probe?.checked_at || '未运行'),
    card('', '', envTable)));

  root.replaceChildren(...parts);
}

/* ---------------- decisions ---------------- */

async function submitDecision(payload) {
  return api('/api/decisions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Workbench-Request': '1' },
    body: JSON.stringify(payload),
  });
}

function decisionCard(item, onDone, manufacturingHttpEnabled) {
  const note = h('textarea', { class: 'note-input', placeholder: '可选：记录理由（写入回执）', maxlength: '2000' });
  const isFabrication = item.gate === 'fabrication';
  const confirm = isFabrication ? h('input', { type: 'checkbox' }) : null;
  const ack = isFabrication ? h('input', { type: 'checkbox' }) : null;

  const options = h('div', { class: 'options' });
  for (const option of item.options || []) {
    options.append(h('div', { class: 'option' },
      h('div', { class: 'opt-main' },
        h('div', { class: 'opt-label' }, option.label, option.recommended ? h('span', { class: 'opt-tag', text: '推荐' }) : null),
        h('div', { class: 'opt-detail', text: option.detail || '' })),
      h('button', {
        class: 'btn small ' + (option.recommended ? 'primary' : ''),
        type: 'button',
        disabled: isFabrication && !manufacturingHttpEnabled,
        title: isFabrication && !manufacturingHttpEnabled
          ? '制造批准当前禁用：隔离全链验收通过后由本人在本机执行 freeze.py --approve' : '',
        onclick: async (event) => {
          const button = event.currentTarget;
          if (isFabrication && !(confirm.checked && ack.checked)) {
            toast('制造授权需要同时勾选两项确认。', true);
            return;
          }
          if (isFabrication && !manufacturingHttpEnabled) {
            toast('制造批准当前禁用（见 ROLLBACK.md 与验证中心）。', true);
            return;
          }
          button.disabled = true;
          try {
            const payload = { project: item.project, gate: item.gate, choice: option.id, note: note.value };
            if (isFabrication) {
              payload.confirm_manufacturing = true;
              payload.acknowledge_irreversible = true;
            }
            await submitDecision(payload);
            toast('已记录回执：' + item.title + ' → ' + option.label);
            onDone();
          } catch (error) {
            toast(error.message, true);
            button.disabled = false;
          }
        },
      }, '选择')));
  }

  const body = [
    h('div', { class: 'row-title', text: item.title }),
    h('div', { class: 'why', text: item.why }),
    h('div', { class: 'impact' }, ...(item.impact || []).map((id) => h('span', { class: 'tag', text: id }))),
    options,
    note,
  ];
  if (isFabrication) {
    body.push(h('label', { class: 'confirm-line' }, confirm, '我确认当前候选身份与制造范围（普通选择不构成授权）。'));
    body.push(h('label', { class: 'confirm-line' }, ack, '我理解打样/贴片/付款不可撤销，并承担费用与风险。'));
  }
  if (item.reversible) body.push(h('div', { class: 'row-sub', style: 'margin-top:8px' }, item.reversible));
  return h('div', { class: 'decision', id: item.gate }, ...body);
}

async function renderDecisions(view, root) {
  const parts = [];
  let gateData = {};
  let operations = {};
  try { gateData = await api('/api/decisions'); } catch (error) { gateData = {}; }
  try { operations = await api('/api/operations'); } catch (error) { operations = {}; }
  const manufacturingHttpEnabled = operations.manufacturing_approval_http?.enabled === true;

  const pending = (view.home?.pending_decisions || []);
  const pendingKeys = new Set(pending.map((d) => d.project + ':' + d.gate));
  const all = [];
  for (const [project, block] of Object.entries(gateData)) {
    for (const [gateId, gate] of Object.entries(block.gates || {})) {
      all.push({ project, projectTitle: (view.projects || []).find((p) => p.id === project)?.title || project,
        gate: gateId, ...gate, pending: !gate.closed && pendingKeys.has(project + ':' + gateId) });
    }
  }
  const open = all.filter((item) => !item.closed);
  const closed = all.filter((item) => item.closed);

  parts.push(h('div', { class: 'grid grid-3', style: 'margin-bottom:18px' },
    card('待决策', '阻塞人工门禁', metric(open.length, '项')),
    card('已关闭', '有回执', metric(closed.length, '项')),
    card('回执存储', '仓库之外', h('div', { class: 'sub mono', text: Object.values(gateData)[0]?.store || '本机私有目录' }))));

  if (pending.length) {
    parts.push(h('div', { class: 'section' }, sectionHead('收件箱', '选择后立即写回执并重建视图'),
      ...pending.map((item) => decisionCard(item, () => location.reload(), manufacturingHttpEnabled))));
  } else {
    parts.push(card('收件箱', null, h('p', { class: 'empty', text: '没有待决策事项。' })));
  }

  const history = [];
  for (const block of Object.values(gateData)) {
    for (const receipt of block.receipts || []) {
      history.push(row(`${receipt.project} · ${receipt.gate} → ${receipt.choice}`,
        `${receipt.decided_at} · scope=${receipt.scope} · kind=${receipt.authorization_kind}` +
        (receipt.candidate?.release_hash ? ` · 候选 ${String(receipt.candidate.release_hash).slice(0, 12)}…` : '') +
        (receipt.note ? ` · ${receipt.note}` : ''),
        pill(receipt.authorizes_manufacturing ? '制造授权' : '记录', receipt.authorizes_manufacturing ? 'bad' : 'info')));
    }
  }
  parts.push(h('div', { class: 'section' }, sectionHead('回执历史', '绑定候选身份；旧候选授权自动失效'),
    card('', '', history.length ? h('div', { class: 'list' }, ...history)
      : h('p', { class: 'empty', text: '尚无回执。' }))));

  parts.push(h('div', { class: 'section' }, card('操作边界', '工作台不提供任意命令执行',
    h('div', { class: 'list' },
      row('只读验证', 'HTTP 可执行：读状态、运行只读探针、打开白名单文档。'),
      row('重新生成', '仅本机 CLI：python3 workbench/run_check.py <project> <check|all>'),
      row('正式冻结', '仅本机 CLI + 人工授权回执：python3 workbench/freeze.py')))));

  root.replaceChildren(...parts);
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
  if ($('#title')) $('#title').textContent = view.title || '硬件工作台';
  if ($('#objective')) $('#objective').textContent = view.objective || '';
  if ($('#generated')) $('#generated').textContent = '生成于 ' + (view.generated_at || '—');
  const envLine = $('#env-line');
  if (envLine) {
    const probe = view.environment?.probe || {};
    const drift = (probe.drift || []).map((d) => d.component);
    envLine.append(pill(
      probe.ok === true ? '环境合同满足' : (probe.ok === false ? '环境合同有问题' : '未运行环境探针'),
      probe.ok === true ? 'ok' : 'warn'));
    if (drift.length) envLine.append(' ', pill('漂移：' + drift.join('、'), 'warn'));
  }
  try {
    if (page === 'home') renderHome(view, root);
    else if (page === 'project') renderProject(view, root);
    else if (page === 'verify') renderVerify(view, root);
    else if (page === 'decisions') await renderDecisions(view, root);
    else root.replaceChildren(h('p', { class: 'empty', text: '未知页面。' }));
  } catch (error) {
    fail(root, error);
  }
})();
