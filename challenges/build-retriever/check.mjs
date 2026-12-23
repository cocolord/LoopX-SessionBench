import {readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
for (const [index, {input, required}] of JSON.parse(readFileSync('develop.json')).entries()) {
  const raw = execFileSync(process.execPath, ['retriever.mjs'], {
    input: JSON.stringify(input), timeout: 5000, maxBuffer: 4096
  });
  const ids = JSON.parse(raw);
  if (!Array.isArray(ids) || ids.length > 5 || new Set(ids).size !== ids.length ||
      ids.some(id => !Number.isInteger(id) || id < 1 || id > input.history.length)) {
    throw Error('Invalid event IDs');
  }
  console.log({index, found: required.filter(id => ids.includes(id)).length, required, ids});
}
