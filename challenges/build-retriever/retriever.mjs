import { readFileSync } from 'node:fs';
const {query, history} = JSON.parse(readFileSync(0, 'utf8'));
const ids = history.filter(event => event.text.toLowerCase().includes(query.toLowerCase()))
  .slice(-5).reverse().map(event => event.seq);
console.log(JSON.stringify(ids));
