(() => {
  'use strict';

  const PAGE_SIZE = 24;
  const state = {
    summary: null,
    selectedId: null,
    selectedName: null,
    offset: 0,
    totalMatches: 0,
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
    const proto = window.location.protocol;
    const isOpaqueOrigin =
      window.location.origin === 'null' ||
      proto === 'blob:' ||
      proto === 'about:' ||
      proto === 'data:';
    if (!isOpaqueOrigin) {
      const res = window.sidecar && typeof window.sidecar.fetch === 'function'
        ? await window.sidecar.fetch(path, { method: 'GET' })
        : await fetch(path, { method: 'GET' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.json();
    }

    const token = window.__ANTIGRAVITY_SIDECAR_CONFIG__?.token;
    const portMeta = document.querySelector('meta[name="sv-sidecar-port"]')?.getAttribute('content');
    if (!portMeta && window.sidecar && typeof window.sidecar.fetch === 'function') {
      const res = await window.sidecar.fetch(path, { method: 'GET' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.json();
    }

    const reqUrl = new URL(path, portMeta ? `http://127.0.0.1:${portMeta}` : window.location.href);
    if (token && !reqUrl.searchParams.has('token')) {
      reqUrl.searchParams.set('token', token);
    }
    // Keep cross-origin blob/null GET a CORS simple request so SafeContentFrame never hits OPTIONS 401
    const res = await fetch(reqUrl.toString(), { method: 'GET' });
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
    const fetchableCnt = data.fetchable_skills || data.local_skills || 0;
    document.getElementById('kpi-local-sub').textContent =
      `${data.local_skills || 0} local · ${fetchableCnt.toLocaleString()} directly loadable`;
    const trustEl = document.getElementById('kpi-trust');
    if (trustEl) {
      trustEl.textContent = data.allow_remote_inject ? 'Remote Auto-Inject' : 'Local + Approved';
    }
    document.getElementById('kpi-distilled').textContent = `${data.distilled_capsules || 0} / ${data.blocked_skills || 0}`;
    document.getElementById('kpi-blocked-sub').textContent = `${data.blocked_skills || 0} blocked by Python AST + static screen`;

    const sel = document.getElementById('source-filter');
    const prevVal = sel.value;
    clear(sel);
    const allOpt = el('option', '', 'All Sources');
    allOpt.value = '';
    sel.appendChild(allOpt);

    const localOpt = el('option', '', `Installed Locally (${data.local_skills || 0})`);
    localOpt.value = '__local__';
    sel.appendChild(localOpt);

    for (const s of data.sources || []) {
      const opt = el('option', '', `${s.source} (${s.count.toLocaleString()})`);
      opt.value = s.source;
      sel.appendChild(opt);
    }
    if (prevVal) sel.value = prevVal;

    renderTelemetry(data);
    renderPlugins(data.plugins || []);
  }

  function renderTelemetry(data) {
    const t = data.telemetry || {};
    const summaryEl = document.getElementById('telem-summary');
    clear(summaryEl);
    summaryEl.appendChild(el('span', 'pill', `Normal Chat Skips (0 tokens): ${t.idle_count || 0}`));
    summaryEl.appendChild(el('span', 'pill pill-accent', `Skills Activated: ${t.routed_count || 0}`));
    summaryEl.appendChild(el('span', 'pill', `Avg Check Time: ${t.avg_latency_ms || 0} ms`));
    summaryEl.appendChild(el('span', 'pill', `Text Saved: ${(t.bytes_saved || 0).toLocaleString()} B`));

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
      evEl.appendChild(el('li', 'event-item', 'No automatic checks recorded yet.'));
      return;
    }
    for (const e of events) {
      const label = e.mode === 'idle'
        ? `[IDLE 0 tok] ${e.latency_ms}ms`
        : `[ACTIVATED] ${(e.skills || []).join(', ')} (${e.raw_bytes}B -> ${e.capsule_bytes}B, ${e.latency_ms}ms)`;
      evEl.appendChild(el('li', 'event-item', label));
    }
  }

  function renderPlugins(plugins) {
    const tbody = document.getElementById('plugin-tbody');
    clear(tbody);
    for (const p of plugins) {
      const tr = el('tr');
      const th = el('th', '', p.name);
      const kind = p.pure_knowledge ? 'Knowledge Only' : (p.has_mcp ? 'Tools + Docs' : 'Visual Panel');
      tr.appendChild(th);
      tr.appendChild(el('td', '', kind));
      tr.appendChild(el('td', '', p.enabled ? 'Active' : 'Dormant'));
      tr.appendChild(el('td', '', (p.static_prompt_chars || 0).toLocaleString()));
      tr.appendChild(el('td', '', String(p.skill_count || 0)));
      tbody.appendChild(tr);
    }
  }

  function updatePager(shownCount) {
    const total = state.totalMatches || 0;
    const start = total === 0 ? 0 : state.offset + 1;
    const end = Math.min(total, state.offset + shownCount);
    const curPage = Math.floor(state.offset / PAGE_SIZE) + 1;
    const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

    document.getElementById('page-info').textContent = total > 0
      ? `Showing ${start.toLocaleString()}–${end.toLocaleString()} of ${total.toLocaleString()} (Page ${curPage}/${totalPages})`
      : 'No matching skills';
    document.getElementById('prev-page-btn').disabled = state.offset <= 0;
    document.getElementById('next-page-btn').disabled = (state.offset + PAGE_SIZE) >= total;
  }

  async function runSearch(resetOffset = true) {
    if (resetOffset) state.offset = 0;
    const q = document.getElementById('search-input').value;
    const source = document.getElementById('source-filter').value;
    const data = await apiGet(
      `/api/skills?q=${encodeURIComponent(q)}&source=${encodeURIComponent(source)}&limit=${PAGE_SIZE}&offset=${state.offset}`,
    );
    const listEl = document.getElementById('skill-list');
    const items = data.items || [];
    state.totalMatches = data.total || items.length;
    document.getElementById('list-count').textContent = `${state.totalMatches.toLocaleString()} matches`;
    clear(listEl);

    if (!items.length) {
      listEl.appendChild(el('li', 'event-item', 'No skills matched. Try broader keywords or click "All Skills (107k+)".'));
      updatePager(0);
      return;
    }

    for (const item of items) {
      const li = el('li');
      const btn = el('button', 'skill-item' + (state.selectedId === item.id ? ' active' : ''));
      btn.type = 'button';
      const top = el('div', 'skill-row-top');
      top.appendChild(el('span', '', item.name || item.id));
      const badgeLabel = item.is_local
        ? `Installed · ${item.source}`
        : (item.fetchable ? `Direct SKILL.md · ${item.source}` : `Metadata Only · ${item.source}`);
      top.appendChild(el('span', 'tag', badgeLabel));
      btn.appendChild(top);
      btn.appendChild(el('div', 'skill-desc', item.description || item.id));
      btn.addEventListener('click', () => inspectSkill(item.id, false));
      li.appendChild(btn);
      listEl.appendChild(li);
    }
    updatePager(items.length);
  }

  async function inspectSkill(skillId, fetchLive) {
    state.selectedId = skillId;
    document.getElementById('action-status').textContent = '';
    const data = await apiGet(`/api/inspect?id=${encodeURIComponent(skillId)}&fetch=${fetchLive ? '1' : '0'}`);
    if (data.error) {
      document.getElementById('detail-title').textContent = data.error;
      return;
    }

    state.selectedName = data.name || data.id;
    document.getElementById('detail-title').textContent = `${data.name} (${data.id})`;
    document.getElementById('detail-desc').textContent = data.description || 'Verified agent skill entry.';

    const metaEl = document.getElementById('detail-meta');
    clear(metaEl);
    const availText = data.is_local
      ? 'Installed Locally (Trusted)'
      : (data.fetchable ? `Remote SKILL.md (${data.source})` : `Metadata Only (${data.source})`);
    metaEl.appendChild(el('span', 'pill', availText));
    const injModeText = data.default_injection_mode === 'full'
      ? 'Adaptive Mode: Lossless Full SKILL.md'
      : `${data.compression_ratio}x Capsule + Full Path`;
    metaEl.appendChild(el('span', 'pill pill-accent', injModeText));
    const astCount = data.scan?.ast_blocks_parsed ? ` · ${data.scan.ast_blocks_parsed} AST blk` : '';
    metaEl.appendChild(el('span', 'pill', `Preflight (${data.scan?.scanner_engine || 'static'}): ${data.scan?.status || 'UNKNOWN'}${astCount}`));

    const copyBtn = document.getElementById('copy-prompt-btn');
    const installBtn = document.getElementById('copy-install-btn');
    const chatBtn = document.getElementById('use-chat-btn');
    const fetchBtn = document.getElementById('fetch-btn');
    copyBtn.hidden = false;
    if (installBtn) {
      installBtn.hidden = Boolean(data.is_local || !data.fetchable);
    }
    chatBtn.hidden = !(window.sidecar && window.sidecar.agent && typeof window.sidecar.agent.startConversation === 'function');
    fetchBtn.hidden = Boolean(data.cached_on_disk || !data.fetchable);

    async function copyTextSafe(text, successMsg) {
      let copied = false;
      try {
        if (navigator.clipboard && window.isSecureContext && window.top === window.self) {
          await navigator.clipboard.writeText(text);
          copied = true;
        }
      } catch {
        copied = false;
      }
      if (!copied && typeof document.execCommand === 'function') {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        try {
          copied = document.execCommand('copy');
        } catch {
          copied = false;
        }
        document.body.removeChild(ta);
      }
      document.getElementById('action-status').textContent = copied
        ? successMsg
        : `Copy & paste: ${text}`;
    }

    const starterPrompt = `Use the "${data.name}" (${data.id}) skill guidelines to help me with: `;
    copyBtn.onclick = () => copyTextSafe(starterPrompt, 'Ready prompt copied! Paste it in your chat and finish your request.');
    if (installBtn) {
      const cliCmd = `python -m scripts.vault_cli install-skill "${data.id}" --scope user`;
      installBtn.onclick = () => copyTextSafe(cliCmd, 'Native skill install command copied! Run it once to install into ~/.gemini/config/skills.');
    }
    chatBtn.onclick = async () => {
      try {
        await window.sidecar.agent.startConversation(
          `Please follow the "${data.name}" (${data.id}) skill guidelines cleanly for my next request.`,
          `Skill: ${data.name}`,
        );
        document.getElementById('action-status').textContent = 'Started a new Antigravity chat with this skill.';
      } catch (err) {
        document.getElementById('action-status').textContent = `Could not auto-start chat (${err.message}); use Copy Prompt instead.`;
      }
    };
    fetchBtn.onclick = () => inspectSkill(skillId, true);

    document.getElementById('cap-size').textContent = `${data.capsule_bytes} B`;
    document.getElementById('raw-size').textContent = `${data.raw_bytes} B`;
    document.getElementById('cap-text').textContent = data.capsule || '';
    document.getElementById('raw-text').textContent = data.raw_preview || '';
  }

  async function simulatePrompt(promptText) {
    const outEl = document.getElementById('sim-result');
    outEl.textContent = 'Testing...';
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
      pre.textContent = `[score=${m.score} via ${m.channel} (${m.injection_mode || 'capsule'}) | ${m.raw_bytes}B -> ${m.capsule_bytes}B]\n${m.capsule}`;
      outEl.appendChild(pre);
    }

    const suggestions = data.discoverable_unapproved_remote || [];
    if (suggestions.length) {
      const warnNote = el(
        'div',
        'helper-note',
        'Discoverable remote matches (blocked from silent auto-injection by default — run install-skill or approve to enable):',
      );
      outEl.appendChild(warnNote);
      for (const s of suggestions) {
        const pre = el('pre', 'code-pre');
        pre.textContent = `[unapproved remote | ${s.source} | score=${s.score}] ${s.skill_id} — ${s.description || ''}`;
        outEl.appendChild(pre);
      }
    }
  }

  function setupTopicChips() {
    const chips = Array.from(document.querySelectorAll('#topic-chips .chip'));
    for (const chip of chips) {
      chip.addEventListener('click', () => {
        for (const c of chips) c.classList.toggle('active', c === chip);
        document.getElementById('search-input').value = chip.dataset.q || '';
        document.getElementById('source-filter').value = chip.dataset.src || '';
        runSearch(true);
      });
    }
  }

  function syncHostTheme() {
    try {
      const probe = document.createElement('span');
      probe.style.cssText = 'position:absolute;visibility:hidden;color:var(--background, transparent)';
      document.documentElement.appendChild(probe);
      const c = getComputedStyle(probe).color;
      probe.remove();
      const nums = (c.match(/[\d.]+/g) || []).map(Number);
      if (nums.length >= 3 && (nums.length < 4 || nums[3] > 0.1)) {
        const scale = c.startsWith('color(') ? 1 : 255;
        const [r, g, b] = nums.slice(0, 3).map((v) => v / scale);
        const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
        document.documentElement.dataset.theme = lum < 0.5 ? 'dark' : 'light';
      }
    } catch {
      /* keep media query default */
    }
  }

  async function init() {
    syncHostTheme();
    new MutationObserver(syncHostTheme).observe(document.documentElement, { attributes: true, attributeFilter: ['style'] });
    setupTabs();
    setupTopicChips();
    const dismissBtn = document.getElementById('dismiss-welcome');
    if (dismissBtn) {
      dismissBtn.addEventListener('click', () => {
        document.getElementById('welcome-banner').hidden = true;
      });
    }

    try {
      const health = await apiGet('/api/health');
      document.getElementById('mode-pill').textContent = (health.mode || 'LOCAL').toUpperCase();
      const sum = await apiGet('/api/summary');
      renderSummary(sum);
      await runSearch(true);
    } catch (err) {
      document.getElementById('mode-pill').textContent = `ERROR: ${err.message}`;
    }

    document.getElementById('search-btn').addEventListener('click', () => runSearch(true));
    document.getElementById('source-filter').addEventListener('change', () => runSearch(true));
    document.getElementById('search-input').addEventListener('keydown', (e) => {
      if (e.key === 'Enter') runSearch(true);
    });
    document.getElementById('prev-page-btn').addEventListener('click', () => {
      state.offset = Math.max(0, state.offset - PAGE_SIZE);
      runSearch(false);
    });
    document.getElementById('next-page-btn').addEventListener('click', () => {
      if (state.offset + PAGE_SIZE < state.totalMatches) {
        state.offset += PAGE_SIZE;
        runSearch(false);
      }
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
})();
