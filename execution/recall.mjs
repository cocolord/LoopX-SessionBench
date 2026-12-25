// Runs in a separate offline container. Only the loopback namespace is shared
// with the solver. No checkout, verifier, host credentials or Docker socket.
import { isUtf8 } from 'node:buffer';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createServer } from 'node:net';

const history = readFileSync('/data/history.jsonl', 'utf8').trim().split('\n').map(line => JSON.parse(line));
const prefix = '{"history":' + JSON.stringify(history) + ',"argv":';
const file = '/data/retriever.mjs';
// The operator selects the executable before receiving any solver input.
const [executable, flags] = process.argv[2] === '--bm25'
  ? ['/usr/bin/python3', ['-B', '/data/query.py']]
  : [process.execPath, ['--permission', '--allow-fs-read=' + file, file]];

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
    let argv;
    try { argv = JSON.parse(request); } catch { return socket.destroy(); }
    if (!Array.isArray(argv) || argv.some(x => typeof x !== 'string')) return socket.destroy();
    const start = performance.now();
    const result = spawnSync(executable, flags, {
      input: prefix + JSON.stringify(argv) + '}', env: {}, maxBuffer: 32768,
      timeout: 5000, killSignal: 'SIGKILL'
    });
    const size = result.stdout?.length ?? 0;
    const ok = result.status === 0 && !result.error && size <= 32768 && isUtf8(result.stdout);
    const output = ok ? result.stdout.toString('utf8') : '';
    console.log(JSON.stringify({ok, size, ms: Math.round(performance.now() - start)}));
    socket.end(JSON.stringify({ok, output}));
  });
}).listen(7412, '127.0.0.1');
