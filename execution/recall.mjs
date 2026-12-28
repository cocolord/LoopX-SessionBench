// Runs in a separate offline container. Only the loopback namespace is shared
// with the solver. No checkout, verifier, host credentials or Docker socket.
import { isUtf8 } from 'node:buffer';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createServer } from 'node:net';

const history = readFileSync('/data/history.jsonl', 'utf8').trim().split('\n').map(line => JSON.parse(line));
const archive = '{"history":' + JSON.stringify(history);
const file = '/data/retriever.mjs';
// The operator selects the executable before receiving any solver input.
const [executable, flags] = process.argv[2] === '--bm25'
  ? ['/usr/bin/python3', ['-B', '/data/query.py']]
  : [process.execPath, ['--permission', '--allow-fs-read=' + file, file]];

function invoke(input, limit) {
  const start = performance.now();
  const result = spawnSync(executable, flags, {
    input, env: {}, maxBuffer: limit, timeout: 5000, killSignal: 'SIGKILL'
  });
  const size = result.stdout?.length ?? 0;
  const ok = result.status === 0 && !result.error && size <= limit && isUtf8(result.stdout);
  return {ok, output: ok ? result.stdout.toString('utf8') : '', size,
          ms: Math.round(performance.now() - start)};
}

// Build once per view. Only the worker retains the submitted JSON snapshot.
// A failed build cannot silently fall back to a different retrieval policy.
let prefix = archive + ',"argv":';
if (process.argv[2] === '--indexed') {
  const build = invoke(archive + ',"build_index":true,"argv":[]}', 8 * 1024 * 1024);
  try {
    const value = JSON.parse(build.output);
    if (value === null || typeof value !== 'object') throw new Error();
    prefix = archive + ',"index":' + build.output + ',"argv":';
  } catch {
    build.ok = false;
    prefix = null;
  }
  console.log(JSON.stringify({index: {ok: build.ok, size: build.size, ms: build.ms}}));
}

// The operator samples this counter after a model batch. Never log arguments.
let attempts = 0;
let calls = 0;
let sealed = false;
// Only the operator can signal this container. Count calls completed before
// this callback, including any synchronous invocation already in progress.
process.once('SIGUSR2', () => {
  sealed = true;
  console.log(JSON.stringify({sealed: calls}));
});
createServer({allowHalfOpen: true}, socket => {
  let request = '';
  socket.setEncoding('utf8');
  socket.on('error', () => socket.destroy());
  socket.setTimeout(10000, () => socket.destroy());
  socket.on('data', chunk => {
    request += chunk;
    if (request.length > 65536) socket.destroy();
  });
  socket.on('end', () => {
    if (sealed) return socket.destroy();
    let argv;
    try { argv = JSON.parse(request); } catch { return socket.destroy(); }
    if (!Array.isArray(argv) || argv.some(x => typeof x !== 'string')) return socket.destroy();
    const {ok, output, size, ms} = prefix === null
      ? {ok: false, output: '', size: 0, ms: 0}
      : invoke(prefix + JSON.stringify(argv) + '}', 32768);
    if (argv.length !== 1 || argv[0] !== '--help') attempts++;
    console.log(JSON.stringify({ok, size, ms, attempts, call: ++calls}));
    socket.end(JSON.stringify({ok, output}));
  });
}).listen(7412, '127.0.0.1');
