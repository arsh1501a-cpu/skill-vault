const state = {
  summary: null,
  selectedId: null,
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

async function apiGet(path) {
  const url = new URL(path, window.location.origin);
  const token = window.__ANTIGRAVITY_SIDECAR_CONFIG__?.token;
  if (token) url.searchParams.set('token', token);
  const res = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

function setupTabs() {
  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
  const panels = Array.from(document.querySelectorAll('[role="tabpanel"]'));

  function activate(tab) {
    const targetId = `panel-${tab.id.replace('tab-', '')}`;
    for (const t of tabs) {
      t.setAttribute('aria-selected', String(t === tab));
    }
    for (const p of panels) {
      const match = p.id === targetId;
      p.hidden = !match;
      if (match) p.setAttribute('tabindex', '0');
      else p.removeAttribute('tabindex');
    }
  }

  tabs.forEach((tab, idx) => {
    tab.addEventListener('click', () => activate(tab));
    tab.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight') activate(tabs[(idx + 1) % tabs.length]);
      if (e.key === 'ArrowLeft') activate(tabs[(idx - 1 + tabs.length) % tabs.length]);
    });
  });
}

function renderSummary(data) {
  state.summary = data;
  document.getElementById('kpi-total').textContent = (data.total_skills || 0).toLocaleString();
  document.getElementById('kpi-local-sub').textContent = `${data.local_skills || 0} local · ${data.indexed_triggers || 0} trigger rules`;
  document.getElementById('kpi-distilled').textContent = `${data.distilled_capsules || 0} / ${data.blocked_skills || 0}`;
  document.getElementById('kpi-blocked-sub').textContent = `${data.blocked_skills || 0} remote skills blocked by AST scan`;

  const sel = document.getElementById('source-filter');
  const prevVal = sel.value;
  clear(sel);
  sel.appendChild(el('option', '', 'All Sources'));
  sel.firstChild.value = '';
  for (const s of data.sources || []) {
    const opt = el('option', '', `${s.source} (${s.count.toLocaleString()})`);
    opt.value = s.source;
    sel.appendChild(opt);
  }
  sel.value = prevVal;

  renderTelemetry(data);
  renderPlugins(data.plugins || []);
}

function renderTelemetry(data) {
  const t = data.telemetry || {};
  const summaryEl = document.getElementById('telem-summary');
  clear(summaryEl);
  summaryEl.appendChild(el('span', 'pill', `Idle Skips (0 tokens): ${t.idle_count || 0}`));
  summaryEl.appendChild(el('span', 'pill pill-accent', `Routed Invocations: ${t.routed_count || 0}`));
  summaryEl.appendChild(el('span', 'pill', `Avg Hook Latency: ${t.avg_latency_ms || 0} ms`));
  summaryEl.appendChild(el('span', 'pill', `Raw Skill Bytes Saved: ${(t.bytes_saved || 0).toLocaleString()} B`));

  const barsEl = document.getElementById('source-bars');
  clear(barsEl);
  const maxCnt = Math.max(1, ...(data.sources || []).map((x) => x.count));
  for (const s of (data.sources || []).slice(0, 12)) {
    const li = el('li', 'bar-row');
    li.appendChild(el('span', '', s.source));
    const track = el('div', 'bar-track');
    const fill = el('div', 'bar-fill');
    fill.style.width = `${Math.max(2, Math.round((s.count / maxCnt) * 100))}%`;
    track.appendChild(fill);
    li.appendChild(track);
    li.appendChild(el('span', 'mono-dim', s.count.toLocaleString()));
    barsEl.appendChild(li);
  }

  const evEl = document.getElementById('telem-events');
  clear(evEl);
  const events = t.events || [];
  if (!events.length) {
    evEl.appendChild(el('li', 'event-item', 'No hook events logged yet in telemetry.jsonl.'));
    return;
  }
  for (const e of events) {
    const label = e.mode === 'idle'
      ? `[IDLE 0 tok] ${e.latency_ms}ms`
      : `[ROUTED] ${(e.skills || []).join(', ')} (${e.raw_bytes}B -> ${e.capsule_bytes}B, ${e.latency_ms}ms)`;
    evEl.appendChild(el('li', 'event-item', label));
  }
}

function renderPlugins(plugins) {
  const tbody = document.getElementById('plugin-tbody');
  clear(tbody);
  for (const p of plugins) {
    const tr = el('tr');
    const th = el('th', '', p.name);
    const kind = p.pure_knowledge ? 'Pure Knowledge' : (p.has_mcp ? 'MCP' : 'Sidecar');
    tr.appendChild(th);
    tr.appendChild(el('td', '', kind));
    tr.appendChild(el('td', '', p.enabled ? 'Enabled' : 'Dormant'));
    tr.appendChild(el('td', '', (p.static_prompt_chars || 0).toLocaleString()));
    tr.appendChild(el('td', '', String(p.skill_count || 0)));
    tbody.appendChild(tr);
  }
}

async function runSearch() {
  const q = document.getElementById('search-input').value;
  const source = document.getElementById('source-filter').value;
  const data = await apiGet(`/api/skills?q=${encodeURIComponent(q)}&source=${encodeURIComponent(source)}&limit=40`);
  const listEl = document.getElementById('skill-list');
  document.getElementById('list-count').textContent = `${(data.total || 0).toLocaleString()} matches`;
  clear(listEl);

  for (const item of data.items || []) {
    const li = el('li');
    const btn = el('button', 'skill-item' + (state.selectedId === item.id ? ' active' : ''));
    btn.type = 'button';
    const top = el('div', 'skill-row-top');
    top.appendChild(el('span', '', item.name || item.id));
    top.appendChild(el('span', 'tag', item.source));
    btn.appendChild(top);
    btn.appendChild(el('div', 'skill-desc', item.description || item.id));
    btn.addEventListener('click', () => inspectSkill(item.id, false));
    li.appendChild(btn);
    listEl.appendChild(li);
  }
}

async function inspectSkill(skillId, fetchLive) {
  state.selectedId = skillId;
  const data = await apiGet(`/api/inspect?id=${encodeURIComponent(skillId)}&fetch=${fetchLive ? '1' : '0'}`);
  if (data.error) {
    document.getElementById('detail-title').textContent = data.error;
    return;
  }

  document.getElementById('detail-title').textContent = `${data.name} (${data.id})`;
  const metaEl = document.getElementById('detail-meta');
  clear(metaEl);
  metaEl.appendChild(el('span', 'pill', data.source));
  metaEl.appendChild(el('span', 'pill pill-accent', `${data.compression_ratio}x Compression`));
  metaEl.appendChild(el('span', 'pill', `AST Scan: ${data.scan?.status || 'UNKNOWN'}`));

  const fetchBtn = document.getElementById('fetch-btn');
  fetchBtn.hidden = Boolean(data.cached_on_disk);
  fetchBtn.onclick = () => inspectSkill(skillId, true);

  document.getElementById('cap-size').textContent = `${data.capsule_bytes} B`;
  document.getElementById('raw-size').textContent = `${data.raw_bytes} B`;
  document.getElementById('cap-text').textContent = data.capsule || '';
  document.getElementById('raw-text').textContent = data.raw_preview || '';
}

async function simulatePrompt(promptText) {
  const outEl = document.getElementById('sim-result');
  outEl.textContent = 'Simulating...';
  const data = await apiGet(`/api/simulate?prompt=${encodeURIComponent(promptText)}`);
  document.getElementById('sim-latency').textContent = `${data.latency_ms} ms`;
  clear(outEl);

  const badge = el(
    'div',
    'pill ' + (data.mode === 'idle' ? 'pill-accent' : ''),
    data.mode === 'idle' ? 'RESULT: {} (0 IDLE TOKENS INJECTED)' : `RESULT: ROUTED ${data.matched.length} CAPSULE(S)`,
  );
  outEl.appendChild(badge);

  for (const m of data.matched || []) {
    const pre = el('pre', 'code-pre');
    pre.textContent = `[score=${m.score} via ${m.channel} | ${m.raw_bytes}B -> ${m.capsule_bytes}B]\n${m.capsule}`;
    outEl.appendChild(pre);
  }
}

async function init() {
  setupTabs();
  try {
    const health = await apiGet('/api/health');
    document.getElementById('mode-pill').textContent = (health.mode || 'LOCAL').toUpperCase();
    const sum = await apiGet('/api/summary');
    renderSummary(sum);
    await runSearch();
  } catch (err) {
    document.getElementById('mode-pill').textContent = `ERROR: ${err.message}`;
  }

  document.getElementById('search-btn').addEventListener('click', () => runSearch());
  document.getElementById('source-filter').addEventListener('change', () => runSearch());
  document.getElementById('search-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') runSearch();
  });
  document.getElementById('refresh-telemetry').addEventListener('click', async () => {
    renderSummary(await apiGet('/api/summary'));
  });
  document.getElementById('sim-run').addEventListener('click', () => {
    const val = document.getElementById('sim-prompt').value;
    if (val.trim()) simulatePrompt(val);
  });
  document.getElementById('sim-sample-idle').addEventListener('click', () => {
    const p = 'Explain what HTTP 429 means in 1 sentence.';
    document.getElementById('sim-prompt').value = p;
    simulatePrompt(p);
  });
  document.getElementById('sim-sample-docker').addEventListener('click', () => {
    const p = 'Audit Dockerfile for security issues and check flags.ts';
    document.getElementById('sim-prompt').value = p;
    simulatePrompt(p);
  });
}

init();
