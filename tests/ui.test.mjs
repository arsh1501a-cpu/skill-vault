import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import { buildSidecarHtml, startStandaloneServer } from '../sidecars/zips_ui/server.mjs';

const __dirname = fileURLToPath(new URL('.', import.meta.url));
const WEB_DIR = join(__dirname, '..', 'sidecars', 'zips_ui', 'web');
const DOCS_DIR = join(__dirname, '..', 'docs');

test('UI and docs static assets follow security hygiene (no innerHTML sinks or external scripts)', () => {
  const dirs = [[WEB_DIR, 'app.js']];
  if (existsSync(join(DOCS_DIR, 'index.html'))) {
    dirs.push([DOCS_DIR, 'site.js']);
  }
  for (const [dir, jsName] of dirs) {
    const html = readFileSync(join(dir, 'index.html'), 'utf-8');
    const js = readFileSync(join(dir, jsName), 'utf-8');
    const css = readFileSync(join(dir, 'styles.css'), 'utf-8');

    assert.match(html, /meta name="color-scheme" content="light dark"/);
    assert.doesNotMatch(html, /cdn\.tailwindcss\.com|unpkg\.com|jsdelivr/i);
    assert.doesNotMatch(js, /\.innerHTML\s*=/);
    assert.doesNotMatch(js, /\beval\s*\(/);
    assert.match(css, /color-scheme:\s*light dark/);
    if (dir === WEB_DIR) {
      assert.match(html, /id="copy-install-btn"/);
      assert.match(js, /Direct SKILL\.md/);
      assert.match(js, /Metadata Only/);
    }
  }
});

test('Antigravity AuxPane HTML embeds inline assets and avoids frame-blocking headers', () => {
  const sidecarHtml = buildSidecarHtml('49999');
  assert.match(sidecarHtml, /<meta name="sv-sidecar-port" content="49999" \/>/);
  assert.match(sidecarHtml, /<style>/);
  assert.match(sidecarHtml, /<script src="\/preload\.js"><\/script>/);
  assert.match(sidecarHtml, /<script>\r?\n/);
  assert.doesNotMatch(sidecarHtml, /<link rel="stylesheet" href="\/styles\.css"/);
  assert.doesNotMatch(sidecarHtml, /<script src="\/app\.js"/);
  assert.equal((sidecarHtml.match(/<\/script>/g) || []).length, 2);

  const serverSrc = readFileSync(join(__dirname, '..', 'sidecars', 'zips_ui', 'server.mjs'), 'utf-8');
  const sidecarHeadersBlock = serverSrc.match(/const SIDECAR_HEADERS = \{[\s\S]*?\};/)?.[0] || '';
  assert.ok(sidecarHeadersBlock.length > 0);
  assert.doesNotMatch(sidecarHeadersBlock, /frame-ancestors/i);
  assert.match(sidecarHeadersBlock, /Access-Control-Allow-Origin/);
});

test('Standalone sidecar server serves pages with CSP headers and rejects POST', async () => {
  const srv = startStandaloneServer(0);
  await new Promise((resolve) => srv.once('listening', resolve));
  const { port } = srv.address();
  const base = `http://127.0.0.1:${port}`;

  try {
    const htmlRes = await fetch(`${base}/`);
    assert.equal(htmlRes.status, 200);
    assert.match(htmlRes.headers.get('content-security-policy') || '', /object-src 'none'/);
    assert.equal(htmlRes.headers.get('x-content-type-options'), 'nosniff');
    const htmlBody = await htmlRes.text();
    assert.match(htmlBody, /Skill Vault/);

    const healthRes = await fetch(`${base}/api/health`);
    assert.equal(healthRes.status, 200);
    const healthJson = await healthRes.json();
    assert.equal(healthJson.ok, true);
    assert.equal(healthJson.mode, 'standalone');

    const postRes = await fetch(`${base}/api/health`, { method: 'POST' });
    assert.equal(postRes.status, 405);

    const simBad = await fetch(`${base}/api/simulate`);
    assert.equal(simBad.status, 400);

    // End-to-end API integration test against an isolated temporary Skill Vault home
    const tmpRoot = mkdtempSync(join(tmpdir(), 'sv-ui-test-'));
    try {
      const cfgDir = join(tmpRoot, 'cfg');
      const skDir = join(cfgDir, 'plugins', 'demo-plugin', 'skills', 'docker-audit');
      const skDir2 = join(cfgDir, 'plugins', 'demo-plugin', 'skills', 'git-hygiene');
      mkdirSync(skDir, { recursive: true });
      mkdirSync(skDir2, { recursive: true });
      writeFileSync(
        join(skDir, 'SKILL.md'),
        '---\nname: docker-audit\ndescription: Audit Dockerfile security.\n---\n# Rules\nNEVER run as root.\n',
      );
      writeFileSync(
        join(skDir2, 'SKILL.md'),
        '---\nname: git-hygiene\ndescription: Keep commit history clean.\n---\n# Rules\nUse imperative commits.\n',
      );
      const vaultHome = join(tmpRoot, 'vault');
      const builtinDir = join(tmpRoot, 'builtin');
      mkdirSync(vaultHome, { recursive: true });
      mkdirSync(builtinDir, { recursive: true });

      const prevHome = process.env.SKILL_VAULT_HOME;
      const prevCfg = process.env.SKILL_VAULT_CONFIG_DIR;
      const prevBuilt = process.env.SKILL_VAULT_BUILTIN_DIR;
      process.env.SKILL_VAULT_HOME = vaultHome;
      process.env.SKILL_VAULT_CONFIG_DIR = cfgDir;
      process.env.SKILL_VAULT_BUILTIN_DIR = builtinDir;
      try {
        execFileSync(process.env.SKILL_VAULT_PYTHON || (process.platform === 'win32' ? 'python' : 'python3'), [
          join(__dirname, '..', 'scripts', 'vault_cli.py'),
          'refresh',
        ]);

        const sumRes = await fetch(`${base}/api/summary`);
        assert.equal(sumRes.status, 200);
        const sumData = await sumRes.json();
        assert.ok(sumData.total_skills >= 1);

        const listRes = await fetch(`${base}/api/skills?q=docker`);
        assert.equal(listRes.status, 200);
        const listData = await listRes.json();
        assert.ok(listData.items.some((i) => i.id.includes('docker-audit')));

        const p1Res = await fetch(`${base}/api/skills?source=__local__&limit=1&offset=0`);
        assert.equal(p1Res.status, 200);
        const p1Data = await p1Res.json();
        assert.equal(p1Data.total, 2);
        assert.equal(p1Data.items.length, 1);

        const p2Res = await fetch(`${base}/api/skills?source=__local__&limit=1&offset=1`);
        assert.equal(p2Res.status, 200);
        const p2Data = await p2Res.json();
        assert.equal(p2Data.total, 2);
        assert.equal(p2Data.items.length, 1);
        assert.notEqual(p1Data.items[0].id, p2Data.items[0].id);

        const inspRes = await fetch(`${base}/api/inspect?id=${encodeURIComponent(listData.items[0].id)}`);
        assert.equal(inspRes.status, 200);
        const inspData = await inspRes.json();
        assert.equal(inspData.scan.status, 'PASS');
        assert.ok(inspData.capsule.includes('NEVER run as root') || inspData.capsule.includes('!run as root'));

        const simIdle = await fetch(`${base}/api/simulate?prompt=${encodeURIComponent('Explain HTTP 429 in 1 sentence.')}`);
        assert.equal(simIdle.status, 200);
        const simData = await simIdle.json();
        assert.equal(simData.mode, 'idle');
      } finally {
        if (prevHome === undefined) delete process.env.SKILL_VAULT_HOME;
        else process.env.SKILL_VAULT_HOME = prevHome;
        if (prevCfg === undefined) delete process.env.SKILL_VAULT_CONFIG_DIR;
        else process.env.SKILL_VAULT_CONFIG_DIR = prevCfg;
        if (prevBuilt === undefined) delete process.env.SKILL_VAULT_BUILTIN_DIR;
        else process.env.SKILL_VAULT_BUILTIN_DIR = prevBuilt;
      }
    } finally {
      rmSync(tmpRoot, { recursive: true, force: true });
    }
  } finally {
    await new Promise((resolve) => srv.close(resolve));
  }
});
