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

const { input } = JSON.parse(readFileSync('develop.json'))[0];
for (const argv of [['--help'], [input.query]]) {
  const output = execFileSync(process.execPath, ['retriever.mjs'], {
    input: JSON.stringify({ history: input.history, argv }), timeout: 5000, maxBuffer: 32768
  });
  if (argv[0] === '--help' && !output.toString().trim()) throw Error('Empty help');
  console.log('CLI smoke', argv, output.toString().slice(0, 500));
}
