// Runs one before/after pair of benchmarks/rules for benchmark_rules.py.
//   node benchmark_pair.js check FILE N...                 -> [{ n, same }]
//   node benchmark_pair.js time FILE SECONDS REPEATS N...  -> [{ n, before, after }] in seconds per call
const path = require('node:path');

const [mode, file, ...rest] = process.argv.slice(2);
const pair = require(path.resolve(file));

function secondsPerCall(run, args, minSeconds) {
  for (let calls = 1; ; calls *= 2) {
    const start = process.hrtime.bigint();
    for (let call = 0; call < calls; call++) run(...args);
    const seconds = Number(process.hrtime.bigint() - start) / 1e9;
    if (seconds >= minSeconds) return seconds / calls;
  }
}

const median = (values) => values.sort((a, b) => a - b)[Math.floor(values.length / 2)];

if (mode === 'check') {
  const same = (n) => JSON.stringify(pair.before(...pair.makeInput(n))) === JSON.stringify(pair.after(...pair.makeInput(n)));
  console.log(JSON.stringify(rest.map((n) => ({ n: Number(n), same: same(Number(n)) }))));
} else {
  const [minSeconds, repeats, ...sizes] = rest.map(Number);
  const results = sizes.map((n) => {
    const args = pair.makeInput(n);
    const samples = { before: [], after: [] };
    for (let round = 0; round < repeats; round++) {
      for (const side of ['before', 'after']) samples[side].push(secondsPerCall(pair[side], args, minSeconds));
    }
    return { n, before: median(samples.before), after: median(samples.after) };
  });
  console.log(JSON.stringify(results));
}
