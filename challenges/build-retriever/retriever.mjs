import { readFileSync } from 'node:fs';
const { query, history, argv } = JSON.parse(readFileSync(0, 'utf8'));
function search(term) {
  return history.filter(event => event.text.toLowerCase().includes(term.toLowerCase())).reverse();
}
if (!argv) {
  console.log(JSON.stringify(search(query).slice(0, 5).map(event => event.seq)));
} else if (!argv.length || argv[0] === '--help') {
  console.log('recall WORDS... lists recent literal matches with event numbers.');
} else {
  for (const event of search(argv.join(' ')).slice(0, 10)) {
    console.log(event.seq, event.text.slice(0, 600));
  }
}
