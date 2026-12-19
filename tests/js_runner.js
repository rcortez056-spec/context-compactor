// Reads [{messages, options}, ...] on stdin, prints one result (or error) per case.
const { compact } = require('../docs/compactor.js');

let input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (c) => (input += c));
process.stdin.on('end', () => {
  const cases = JSON.parse(input);
  const out = cases.map((c) => {
    try {
      const o = c.options;
      return compact(c.messages, o.budget, o);
    } catch (e) {
      return { error: e.message };
    }
  });
  process.stdout.write(JSON.stringify(out));
});
