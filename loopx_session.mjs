// Run with Node 24 --experimental-transform-types and a trusted LoopX source tree.
import { createServer } from 'node:net';
import { registerHooks } from 'node:module';
import { existsSync, readFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

registerHooks({
  resolve(specifier, context, next) {
    if (specifier.startsWith('.') && specifier.endsWith('.js') && context.parentURL) {
      const url = new URL(specifier.slice(0, -3) + '.ts', context.parentURL);
      if (existsSync(fileURLToPath(url))) return next(url.href, context);
    }
    return next(specifier, context);
  },
});
const load = (file) =>
  import(pathToFileURL(join(process.argv[2], 'apps/workbench/packages/daemon/src', file)));
const { Store } = await load('store.ts');
const wsr = await load('worker-session-retrieval.ts');
const serve = process.argv[3] === '--serve';
const { history, queries } = JSON.parse(readFileSync(serve ? process.argv[4] : 0, 'utf8'));
const root = mkdtempSync(join(tmpdir(), 'sb-wsr-'));
try {
  const store = new Store(root);
  const threads = new Map();
  store.db.exec('BEGIN');
  // The provider breaks score ties by time, then by session-local turn index.
  // Preserve global history order even when several imports share a millisecond.
  const stamp = (seq) => new Date(Date.UTC(2000, 0, 1) + seq).toISOString();
  const setTime = store.db.prepare('UPDATE events SET ts=? WHERE thread_id=? AND seq=?');
  for (const row of history) {
    if (!threads.has(row.session)) {
      const id = 's' + threads.size;
      store.createThread({
        id,
        agent: 'pi',
        cwd: root,
        title: id,
        permissionMode: 'auto_edit',
        model: 'codex-mini',
        effort: null,
      });
      threads.set(row.session, {
        threadId: id,
        targetAgentId: id,
        targetName: id,
        sessionRef: wsr.opaqueSessionRef(id),
        role: 'prior_Main_session',
        hostObservedState: 'settled',
        requestIds: ['bench'],
        todoIds: ['replay'],
      });
    }
    const target = threads.get(row.session);
    const tid = 'e' + row.seq;
    const start = store.appendEvent(target.threadId, tid, 'turn.started', {
      text: row.text,
      userOrigin: 'person',
    });
    target.maxSeq = store.appendEvent(target.threadId, tid, 'turn.done', {
      stopReason: 'end_turn',
    }).seq;
    setTime.run(stamp(2 * row.seq - 1), target.threadId, start.seq);
    setTime.run(stamp(2 * row.seq), target.threadId, target.maxSeq);
  }
  store.db.exec('COMMIT');
  const targets = [...threads.values()];
  // Import the complete, frozen fixture before querying. The live sync window
  // can stop midway through a long thread even when all its turns are closed.
  const provider = new wsr.WorkbenchSessionRetrievalProvider(store, {
    maxEventsPerSync: targets.reduce((max, t) => Math.max(max, t.maxSeq), 0),
  });
  const engine = new wsr.WorkerSessionRetrieval(provider);
  const scope = {
    schema_version: wsr.WORKER_SESSION_SCOPE_SCHEMA,
    unit_scope_id: 'goal:study',
    goal_id: 'study',
    caller_agent_id: 'desk',
    request_id: 'bench',
    todo_id: 'replay',
  };
  const request = (input) => {
    const parsed = wsr.parseSessionRetrievalInput({ ...input, execute: true });
    const resolved = wsr.resolveScopedSessionTargets(targets, parsed, () => false);
    return engine.execute({ ...parsed, scope }, resolved);
  };
  const invoke = (input) => {
    const result = request(input);
    const { receipt, context } = result;
    // The provider marks a capped result degraded even if it delivers a full page.
    const capped =
      input.operation === 'search' &&
      receipt.status === 'degraded' &&
      receipt.reason_code === 'budget_truncated' &&
      receipt.truncated &&
      context?.hits?.length === input.limit &&
      receipt.result_count === input.limit;
    if (!context || (!receipt.ok && !capped)) throw Error(receipt.reason_code);
    if (input.operation === 'locate' && context.bindings.length !== targets.length)
      throw Error('partial session mapping');
    return result.context;
  };
  invoke({ operation: 'locate' });
  const indexed = store.db
    .prepare('SELECT thread_id,turn_id,turn_input,ts FROM worker_session_retrieval_turns')
    .all();
  if (indexed.length !== history.length)
    throw Error('incomplete LoopX projection ' + indexed.length);
  for (const turn of indexed) {
    const row = history[Number(turn.turn_id.slice(1)) - 1];
    if (turn.thread_id !== threads.get(row.session).threadId || row.text !== turn.turn_input ||
        turn.ts !== stamp(2 * row.seq))
      throw Error('changed turn projection at ' + row.seq);
  }
  if (serve) {
    // Container loopback only. Expose the provider's own receipts, redactions
    // and limits, including degraded/empty results. Never hydrate from history.
    const server = createServer({ allowHalfOpen: true }, (socket) => {
      let data = '';
      socket.setEncoding('utf8');
      socket.on('error', () => {});
      socket.on('data', (chunk) => { data += chunk; });
      socket.on('end', () => {
        try {
          const { receipt, context } = request(JSON.parse(data));
          socket.end(JSON.stringify({ receipt, context }));
        } catch {
          socket.end(JSON.stringify({ error: 'invalid request' }));
        }
      });
    });
    server.listen(7411, '127.0.0.1');
    await new Promise((resolve) => server.on('close', resolve));
  } else {
    const output = queries.map((query) =>
      invoke({ operation: 'search', query, limit: 5 }).hits.map((h) => {
        const id = Number(h.turn_id.slice(1));
        if (!history[id - 1]) throw Error('unknown event');
        return id;
      }),
    );
    console.log(JSON.stringify(output));
  }
  store.db.close();
} finally {
  rmSync(root, { recursive: true, force: true });
}
