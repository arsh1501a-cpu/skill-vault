/**
 * Skill Vault (ZIPS) Sidecar Display Server.
 * Supports Antigravity AuxPane runtime (`sidecar_sdk`) as well as standalone
 * loopback execution (`node server.mjs --port 8765`). Strictly read-only endpoints.
 */
import { execFile } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

const execFileAsync = promisify(execFile);
const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);
const WEB_DIR = join(__dirname, 'web');
const BRIDGE_PY = join(__dirname, 'bridge.py');
const PYTHON_BIN = process.env.SKILL_VAULT_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');

const STATIC_FILES = {
  '/': ['index.html', 'text/html; charset=utf-8'],
  '/index.html': ['index.html', 'text/html; charset=utf-8'],
  '/styles.css': ['styles.css', 'text/css; charset=utf-8'],
  '/app.js': ['app.js', 'application/javascript; charset=utf-8'],
};

const SECURITY_HEADERS = {
  'Content-Security-Policy':
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'",
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer',
};

function readWebAsset(filename) {
  return readFileSync(join(WEB_DIR, filename), 'utf-8');
}

export async function runBridge(args) {
  const { stdout } = await execFileAsync(PYTHON_BIN, ['-u', BRIDGE_PY, ...args], {
    maxBuffer: 4 * 1024 * 1024,
    timeout: 15000,
    env: process.env,
  });
  return JSON.parse(stdout || '{}');
}

export async function handleApiRoute(pathname, searchParams) {
  if (pathname === '/api/health') {
    return {
      status: 200,
      data: {
        ok: true,
        mode: process.env.ANTIGRAVITY_SIDECAR_WEB_PORT ? 'antigravity-sidecar' : 'standalone',
      },
    };
  }
  if (pathname === '/api/summary') {
    return { status: 200, data: await runBridge(['summary']) };
  }
  if (pathname === '/api/skills') {
    const q = searchParams.get('q') || '';
    const src = searchParams.get('source') || '';
    const limit = String(Math.min(Math.max(parseInt(searchParams.get('limit') || '40', 10) || 40, 1), 100));
    const offset = String(Math.max(parseInt(searchParams.get('offset') || '0', 10) || 0, 0));
    return {
      status: 200,
      data: await runBridge(['search', '--q', q, '--source', src, '--limit', limit, '--offset', offset]),
    };
  }
  if (pathname === '/api/inspect') {
    const id = searchParams.get('id') || '';
    if (!id) return { status: 400, data: { error: 'Missing id parameter' } };
    const fetchFlag = searchParams.get('fetch') === '1' ? ['--fetch'] : [];
    return { status: 200, data: await runBridge(['inspect', '--id', id, ...fetchFlag]) };
  }
  if (pathname === '/api/simulate') {
    const prompt = (searchParams.get('prompt') || '').slice(0, 2000);
    if (!prompt.trim()) return { status: 400, data: { error: 'Missing prompt parameter' } };
    const cwd = searchParams.get('cwd') || process.cwd();
    return { status: 200, data: await runBridge(['simulate', '--prompt', prompt, '--cwd', cwd]) };
  }
  return { status: 404, data: { error: 'Not found' } };
}

async function startAntigravitySidecar() {
  const { SidecarApp, Response } = await import('sidecar_sdk');
  const app = new SidecarApp();

  for (const [route, [file, mime]] of Object.entries(STATIC_FILES)) {
    app.page(route, () => new Response(readWebAsset(file), { contentType: mime, headers: SECURITY_HEADERS }));
  }

  for (const apiRoute of ['/api/health', '/api/summary', '/api/skills', '/api/inspect', '/api/simulate']) {
    app.api(
      apiRoute,
      async (data) => {
        const sp = new URLSearchParams();
        if (data && typeof data === 'object') {
          for (const [k, v] of Object.entries(data)) {
            if (v !== undefined && v !== null) sp.set(k, String(v));
          }
        }
        const res = await handleApiRoute(apiRoute, sp);
        return new Response(JSON.stringify(res.data), {
          status: res.status,
          contentType: 'application/json; charset=utf-8',
          headers: SECURITY_HEADERS,
        });
      },
      'GET',
    );
  }
  app.run();
}

export function startStandaloneServer(port = 8765) {
  const server = createServer(async (req, res) => {
    try {
      const url = new URL(req.url || '/', `http://127.0.0.1:${port}`);
      if (req.method !== 'GET') {
        res.writeHead(405, { 'Content-Type': 'application/json', ...SECURITY_HEADERS });
        res.end(JSON.stringify({ error: 'Method not allowed' }));
        return;
      }

      if (url.pathname === '/preload.js') {
        res.writeHead(200, { 'Content-Type': 'application/javascript; charset=utf-8', ...SECURITY_HEADERS });
        res.end('/* standalone mode */\n');
        return;
      }

      if (Object.hasOwn(STATIC_FILES, url.pathname)) {
        const [file, mime] = STATIC_FILES[url.pathname];
        res.writeHead(200, { 'Content-Type': mime, ...SECURITY_HEADERS });
        res.end(readWebAsset(file));
        return;
      }

      if (url.pathname.startsWith('/api/')) {
        const result = await handleApiRoute(url.pathname, url.searchParams);
        res.writeHead(result.status, { 'Content-Type': 'application/json; charset=utf-8', ...SECURITY_HEADERS });
        res.end(JSON.stringify(result.data));
        return;
      }

      res.writeHead(404, { 'Content-Type': 'text/plain', ...SECURITY_HEADERS });
      res.end('Not found');
    } catch (err) {
      res.writeHead(500, { 'Content-Type': 'application/json', ...SECURITY_HEADERS });
      res.end(JSON.stringify({ error: String(err?.message || err) }));
    }
  });

  server.listen(port, '127.0.0.1', () => {
    const addr = server.address();
    const actualPort = typeof addr === 'object' && addr ? addr.port : port;
    process.stdout.write(`Skill Vault UI listening on http://127.0.0.1:${actualPort}\n`);
  });
  return server;
}

const isMain = process.argv[1] && resolve(process.argv[1]) === resolve(__filename);
if (isMain) {
  if (process.env.ANTIGRAVITY_SIDECAR_WEB_PORT) {
    startAntigravitySidecar().catch((err) => {
      process.stderr.write(`Sidecar startup failed: ${String(err)}\n`);
      process.exit(1);
    });
  } else {
    const portIdx = process.argv.indexOf('--port');
    const port = portIdx !== -1 ? parseInt(process.argv[portIdx + 1] || '8765', 10) : 8765;
    startStandaloneServer(Number.isFinite(port) ? port : 8765);
  }
}
