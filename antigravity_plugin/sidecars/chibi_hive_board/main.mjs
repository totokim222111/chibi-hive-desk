import { execFile } from 'node:child_process';
import { createReadStream, readFileSync } from 'node:fs';
import { realpath, stat } from 'node:fs/promises';
import { createServer } from 'node:http';
import { homedir } from 'node:os';
import path from 'node:path';
import { pipeline } from 'node:stream/promises';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

const here = path.dirname(fileURLToPath(import.meta.url));
const installedRoot = '__ROOT_POSIX__';
const installedPython = '__PYTHON_POSIX__';
const root = process.env.CHIBI_HIVE_ROOT || (!installedRoot.startsWith('__')
  ? installedRoot
  : path.resolve(here, '../../..'));
const assets = path.join(root, 'assets');
const python = process.env.CHIBI_HIVE_PYTHON || (!installedPython.startsWith('__')
  ? installedPython
  : (process.platform === 'win32' ? 'python' : 'python3'));
const execute = promisify(execFile);
const hosted = ['ANTIGRAVITY_LS_ADDRESS', 'ANTIGRAVITY_CSRF_TOKEN', 'ANTIGRAVITY_SIDECAR_WEB_PORT']
  .every(key => process.env[key]);
const safeId = /^[a-zA-Z0-9_-]{1,180}$/;
const characters = new Set(['gemhwang', 'claude', 'chatjip']);
const motions = new Set(['idle', 'working', 'research', 'done', 'alert', 'sleep', 'carry']);
const pages = new Map([
  ['/', ['web/index.html', 'text/html; charset=utf-8']],
  ['/styles.css', ['web/styles.css', 'text/css; charset=utf-8']],
  ['/app.js', ['web/app.js', 'text/javascript; charset=utf-8']],
  ['/logo.svg', ['../../assets/logo.svg', 'image/svg+xml']],
]);
const cache = new Map();
const demoNow = Date.now() / 1000;
const demo = {
  conversation_id: 'demo-hive', demo: true, active: true,
  summary: '화면 틀을 맞췄어요. 색상과 알림 위치를 확인하고 있습니다.',
  members: [
    { conversation_id: 'demo-hive', name: '젬짱', role: '조율', model: 'gemini', status: 'working', activity: '작업 순서를 맞추는 중', coordinator: true },
    { conversation_id: 'demo-art', name: '새싹', role: '구현', model: 'gemini', status: 'working', activity: '캐릭터 동작 연결 중' },
    { conversation_id: 'demo-map', name: '모래', role: '조사', model: 'claude', status: 'working', activity: '참고 자료 살펴보는 중', unread_posts: 1 },
    { conversation_id: 'demo-test', name: '별빛', role: '검수', model: 'codex', status: 'needs_you', activity: '색상 승인 대기' },
  ],
  posts: [
    { id: 'first', author: '새싹', author_id: 'demo-art', text: '@젬짱 캐릭터 동작을 연결했어요. 화면에서 확인해 주세요.', timestamp: demoNow - 168 },
    { id: 'second', author: '젬짱', author_id: 'demo-hive', text: '@별빛 완료 알림이 배지 위에서 잘 보이는지 확인해 주세요.', timestamp: demoNow - 112 },
    { id: 'third', author: '별빛', author_id: 'demo-test', text: '@모래 모서리와 글자 대비 확인했어요. 색상만 결정하면 돼요.', timestamp: demoNow - 34 },
  ],
  edges: [
    { id: 'first-demo-hive', from: 'demo-art', to: 'demo-hive' },
    { id: 'second-demo-test', from: 'demo-hive', to: 'demo-test' },
    { id: 'third-demo-map', from: 'demo-test', to: 'demo-map' },
  ],
};

async function liveSwarm(conversation) {
  const key = safeId.test(conversation || '') ? conversation : '';
  const existing = cache.get(key);
  if (existing && Date.now() - existing.at < 1100) return existing.value;
  if (cache.size >= 24) cache.delete(cache.keys().next().value);
  const args = ['-B', '-m', 'hub.watchers.antigravity_watcher'];
  if (key) args.push('--conversation', key);
  const read = execute(python, args, { cwd: root, timeout: 2200, windowsHide: true, maxBuffer: 256 * 1024 })
    .then(({ stdout }) => JSON.parse(stdout))
    .then(result => key && !result.conversation_id ? liveSwarm('') : result)
    .catch(() => {
      cache.delete(key);
      return { unavailable: true };
    });
  cache.set(key, { at: Date.now(), value: read });
  return read;
}

async function hub(route, data) {
  try {
    const endpoint = JSON.parse(readFileSync(path.join(root, 'hub_runtime.json'), 'utf8'));
    if (!Number.isInteger(endpoint.port) || endpoint.port < 1 || endpoint.port > 65535 ||
        typeof endpoint.token !== 'string' || !/^[a-f0-9]{48}$/.test(endpoint.token)) throw new Error('Hub offline');
    const base = 'http://127.0.0.1:' + endpoint.port;
    const options = {
      signal: AbortSignal.timeout(700), redirect: 'error',
      headers: { 'X-Chibi-Hive-Token': endpoint.token },
    };
    if (data) {
      const health = await fetch(base + '/api/health', options);
      if (!health.ok || health.headers.get('x-chibi-hive-ready') !== '1') throw new Error('Hub offline');
      await health.arrayBuffer();
      options.method = 'POST';
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(data);
    }
    const response = await fetch(base + route, options);
    if (response.ok) return await response.json();
  } catch {
    // The board can stay open while the desktop widget is offline.
  }
  return data ? { ok: false } : { requests: [] };
}

async function swarm(data) {
  return data.demo === '1' && !hosted ? demo : liveSwarm(data.conversation);
}

function pendingFocus() {
  return hosted ? hub('/api/focus-queue') : { requests: [] };
}

function acknowledge(data) {
  const request_id = data.request_id;
  if (!hosted || typeof request_id !== 'string' || !/^[a-f0-9]{32}$/.test(request_id)) return { ok: false };
  return hub('/api/focus-queue/ack', { request_id });
}

async function assetFile(relative) {
  const extension = path.extname(relative).toLowerCase();
  if (!['.png', '.webp'].includes(extension) || !relative.split('/').every(piece => /^[\w.-]+$/.test(piece) && !['.', '..'].includes(piece))) {
    return null;
  }
  try {
    const base = await realpath(assets);
    const file = await realpath(path.join(base, relative));
    const relation = path.relative(base, file);
    if (!relation || relation.startsWith('..') || path.isAbsolute(relation)) return null;
    const info = await stat(file);
    if (info.isFile()) return { file, length: info.size, type: extension === '.webp' ? 'image/webp' : 'image/png' };
  } catch {
    // A worker may still be generating the requested sprite.
  }
  return null;
}

async function serveAsset(req, res, pathname) {
  let entry = null;
  if (pathname.startsWith('/api/assets/')) {
    try {
      entry = await assetFile(decodeURIComponent(pathname.slice('/api/assets/'.length)));
    } catch {
      // Malformed escapes are rejected as an unknown asset.
    }
  } else {
    const [, , , character, motion, extra] = pathname.split('/');
    if (!extra && characters.has(character) && motions.has(motion)) {
      const base = 'characters/' + character + '/';
      const candidates = ['anim/' + motion + '.webp', 'keyframes_rgba/' + motion + '.png'];
      if (motion === 'carry') candidates.push('sheet_crops/side.png');
      candidates.push('sheet_crops/front.png');
      for (const candidate of candidates) {
        entry = await assetFile(base + candidate);
        if (entry) break;
      }
      if (!entry) {
        res.writeHead(200, { 'Content-Type': 'image/svg+xml', 'Cache-Control': 'no-store' });
        res.end(readFileSync(path.join(here, '../../assets/logo.svg')));
        return;
      }
    }
  }
  if (!entry) {
    res.writeHead(404).end();
    return;
  }
  res.writeHead(200, { 'Content-Type': entry.type, 'Content-Length': entry.length,
    'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, max-age=15' });
  try {
    await pipeline(createReadStream(entry.file), res);
  } catch {
    res.destroy();
  }
}

const assetRequest = pathname => pathname.startsWith('/api/assets/') || pathname.startsWith('/api/avatar/');
const json = (res, content, code = 200) => {
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(JSON.stringify(content));
};

if (hosted) {
  const { SidecarApp, Response } = await import('sidecar_sdk');
  const app = new SidecarApp();
  for (const [route, [file, contentType]] of pages) {
    app.page(route, () => new Response(readFileSync(path.join(here, file), 'utf8'), { contentType }));
  }
  app.api('/api/swarm', swarm, 'GET');
  app.api('/api/pending-focus', pendingFocus, 'GET');
  app.api('/api/pending-focus/ack', acknowledge, 'POST');
  const server = await app.run();
  // The SDK registers exact routes, so delegate only the streaming prefix here.
  const sdkHandler = server.listeners('request')[0];
  server.removeListener('request', sdkHandler);
  server.on('request', (req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    if (req.method === 'GET' && assetRequest(url.pathname)) {
      void serveAsset(req, res, url.pathname).catch(() => res.destroy());
    } else {
      void sdkHandler.call(server, req, res);
    }
  });
} else {
  const port = Number(process.env.CHIBI_HIVE_BOARD_PORT ?? 0);
  const server = createServer((req, res) => {
    const host = req.headers.host || '';
    if (!['127.0.0.1:', 'localhost:'].some(base => host === base + server.address().port)
      || req.headers['sec-fetch-site'] === 'cross-site') {
      json(res, { error: '로컬 주소로 열어 주세요.' }, 403);
      return;
    }
    const url = new URL(req.url, 'http://127.0.0.1');
    if (req.method !== 'GET') {
      json(res, { error: '읽기 전용입니다.' }, 405);
    } else if (assetRequest(url.pathname)) {
      void serveAsset(req, res, url.pathname).catch(() => res.destroy());
    } else if (url.pathname === '/api/swarm') {
      void swarm(Object.fromEntries(url.searchParams)).then(data => json(res, data), () => json(res, { unavailable: true }, 503));
    } else if (url.pathname === '/api/pending-focus') {
      json(res, pendingFocus());
    } else if (url.pathname === '/preload.js') {
      res.writeHead(200, { 'Content-Type': 'text/javascript' }).end('');
    } else if (pages.has(url.pathname)) {
      const [file, type] = pages.get(url.pathname);
      res.writeHead(200, { 'Content-Type': type, 'X-Content-Type-Options': 'nosniff' });
      res.end(readFileSync(path.join(here, file)));
    } else {
      res.writeHead(404).end();
    }
  });
  server.listen(port, '127.0.0.1', () => {
    console.log('http://127.0.0.1:' + server.address().port + '/?demo=1');
  });
}
