const INSTALL_COMMANDS = {
  'inst-antigravity': {
    cmd: 'git clone https://github.com/arsh1501a-cpu/skill-vault.git && cd skill-vault && python install.py --target antigravity --fetch-remote',
    note: 'Installs globally under ~/.gemini/config/plugins/skill-vault (local Windows/macOS/Linux profile — persists across account switches on the same machine).',
  },
  'inst-gemini': {
    cmd: 'git clone https://github.com/arsh1501a-cpu/skill-vault.git && cd skill-vault && python install.py --target gemini-cli --fetch-remote',
    note: 'Installs Gemini CLI extension manifest into ~/.gemini/extensions/skill-vault alongside the PreInvocation catalog router.',
  },
  'inst-cli': {
    cmd: 'pip install -e . && skill-vault refresh --remote && skill-vault ui --port 8765',
    note: 'Installs the standalone CLI and opens the local loopback SwarmUI-style Sidecar Console at http://127.0.0.1:8765.',
  },
};

const BENCHMARKS = [
  { label: 'Legacy MCP + AGENTS.md (Exp B)', tokens: 213722, note: '5 turns · 213,722 tokens (self-conducted 2-task fixture)', highlight: false },
  { label: 'Control A — 23 Plugins ON, ZIPS OFF', tokens: 113886, note: '3 turns · 113,886 total input tokens', highlight: false },
  { label: 'Normal Baseline — 0 Plugins, ZIPS OFF (N1)', tokens: 95494, note: '5 turns (4 web searches) · 95,494 tokens', highlight: false },
  { label: 'ZIPS v2 + 23 Plugins ON (Z2 Post-Fix)', tokens: 63052, note: '2 turns · 63,052 tokens (-44.6% vs Control A)', highlight: true },
  { label: 'ZIPS v2 Pure — 0 Static Plugins (Z1 Post-Fix)', tokens: 31019, note: '2 turns · 31,019 tokens (-67.5% vs N1 fixture)', highlight: true },
];

function setupInstallTabs() {
  const tabs = Array.from(document.querySelectorAll('.inst-tab'));
  const cmdEl = document.getElementById('install-cmd');
  const noteEl = document.getElementById('install-note');
  const copyBtn = document.getElementById('copy-cmd-btn');

  for (const tab of tabs) {
    tab.addEventListener('click', () => {
      for (const t of tabs) t.setAttribute('aria-selected', String(t === tab));
      const cfg = INSTALL_COMMANDS[tab.id];
      if (cfg) {
        cmdEl.textContent = cfg.cmd;
        noteEl.textContent = cfg.note;
      }
    });
  }

  copyBtn.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(cmdEl.textContent || '');
      copyBtn.textContent = 'Copied!';
      setTimeout(() => { copyBtn.textContent = 'Copy Command'; }, 1600);
    } catch {
      copyBtn.textContent = 'Select & Ctrl+C';
    }
  });
}

function renderBenchmarkChart() {
  const root = document.getElementById('benchmark-bars');
  const maxVal = Math.max(...BENCHMARKS.map((b) => b.tokens));
  for (const item of BENCHMARKS) {
    const row = document.createElement('div');
    row.className = 'bench-row';

    const lbl = document.createElement('span');
    lbl.textContent = item.label;

    const track = document.createElement('div');
    track.className = 'bench-track';
    const fill = document.createElement('div');
    fill.className = 'bench-fill' + (item.highlight ? ' highlight' : '');
    fill.style.width = `${Math.max(4, Math.round((item.tokens / maxVal) * 100))}%`;
    track.appendChild(fill);

    const val = document.createElement('code');
    val.textContent = item.note;

    row.appendChild(lbl);
    row.appendChild(track);
    row.appendChild(val);
    root.appendChild(row);
  }
}

setupInstallTabs();
renderBenchmarkChart();
