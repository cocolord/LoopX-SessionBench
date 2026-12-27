#!/usr/bin/env node
import { execFileSync } from 'node:child_process';
import { retrieve } from './policy.mjs';

const seen = new Map();
const receipts = [];
let searches = 0;
function search(query) {
  if (typeof query !== 'string' || !query.trim() || ++searches > 4)
    throw Error('expected up to four nonempty queries');
  const request = {operation: 'search', query, limit: 10};
  const {context, receipt} = JSON.parse(execFileSync('sess', [JSON.stringify(request)]));
  const hits = context?.hits;
  const complete = receipt?.ok === true && (receipt.status === 'completed'
      || (receipt.status === 'empty' && hits?.length === 0));
  const capped = receipt?.status === 'degraded' && receipt.reason_code === 'budget_truncated'
      && receipt.truncated === true && hits?.length === request.limit;
  if ((!complete && !capped) || receipt.operation !== 'search' || !Array.isArray(hits)
      || hits.length !== receipt.result_count || hits.length > request.limit)
    throw Error(receipt?.reason_code ?? 'no provider receipt');
  const {status, reason_code, coverage_state, result_count, truncated} = receipt;
  receipts.push({status, reason_code, coverage_state, result_count, truncated});
  for (const hit of hits) seen.set(hit.turn_id, Object.freeze(hit));
  return hits;
}

const selected = retrieve(process.argv[2], search);
if (searches !== receipts.length) throw Error('incomplete search receipts');
if (!Array.isArray(selected) || selected.length > 5 ||
    new Set(selected.map(h => h.turn_id)).size !== selected.length ||
    selected.some(h => !seen.has(h.turn_id))) throw Error('expected up to five distinct returned turns');
const shown = selected.map(h => seen.get(h.turn_id));
if (process.argv[3] === '--all') {
  for (const hit of seen.values()) if (!shown.includes(hit)) shown.push(hit);
}
console.log(JSON.stringify({searches, receipts, pool: [...seen.keys()], hits: shown}));
