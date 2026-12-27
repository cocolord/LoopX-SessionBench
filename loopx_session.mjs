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
const audit = process.argv[3] === '--audit-projection';
function readHistory(bytes) {
  try {
    // Lossy decoding would let the index and the read agree on altered text.
    const text = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
    const rows = text.trimEnd().split(/\r?\n/).map(line => JSON.parse(line));
    if (rows.every((r, i) => r.seq === i + 1 && typeof r.session === 'string' &&
        r.session && typeof r.text === 'string' && r.text)) return rows;
  } catch {
    // JSON parse errors can include input text. Keep the diagnostic aggregate-only.
  }
  throw Error('expected contiguous history JSONL');
}
const { history, queries } = audit
  ? { history: readHistory(readFileSync(0)) }
  : JSON.parse(readFileSync(serve ? process.argv[4] : 0, 'utf8'));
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
  // Only the operator audit knows the references in advance. It never serves
  // a solver or turns full slice availability into a successful search.
  const counts = {events: history.length, exact_index: 0, prefix_only: 0,
    other_changes: 0, full_reads: 0, pages: 0};
  function readsExactly(target, turnId, expected) {
    let offset = 0;
    const ref = turnId + ':turn';
    while (offset < expected.length) {
      const { context, receipt } = request({ operation: 'read_slice',
        session_ref: target.sessionRef, event_ref: ref, offset, max_chars: 8000 });
      counts.pages++;
      const page = context?.slice;
      if (!receipt?.ok || receipt.status !== 'completed' || receipt.result_count !== 1 ||
          !page || page.turn_id !== turnId || page.event_ref !== ref ||
          page.session_ref !== target.sessionRef || page.offset !== offset ||
          page.total_chars !== expected.length || page.entries.length !== 1 ||
          page.entries[0].event_kind !== 'state_handoff' || page.truncated !== receipt.truncated)
        return false;
      const text = page.entries[0].text;
      if (typeof text !== 'string' || !text.length || text.length > 8000 ||
          !expected.startsWith(text, offset)) return false;
      offset += text.length;
      if (!page.truncated) return page.next_offset === null && offset === expected.length;
      if (page.next_offset !== offset) return false;
    }
    return false;
  }
  const seen = new Set();
  for (const turn of indexed) {
    const row = history[Number(turn.turn_id.slice(1)) - 1];
    const target = row && threads.get(row.session);
    if (!target || turn.thread_id !== target.threadId || turn.turn_id !== 'e' + row.seq ||
        turn.ts !== stamp(2 * row.seq) || seen.has(row.seq)) throw Error('invalid indexed turn');
    seen.add(row.seq);
    if (row.text === turn.turn_input) counts.exact_index++;
    else if (!audit) throw Error('changed turn projection at ' + row.seq);
    else if (row.text.length > 400 && turn.turn_input === row.text.slice(0, 399) + '…')
      counts.prefix_only++;
    else counts.other_changes++;
    if (audit && readsExactly(target, turn.turn_id, row.text)) counts.full_reads++;
  }
  if (audit) {
    console.log(JSON.stringify(counts));
    if (counts.exact_index !== counts.events || counts.full_reads !== counts.events)
      process.exitCode = 2;
  } else if (serve) {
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
