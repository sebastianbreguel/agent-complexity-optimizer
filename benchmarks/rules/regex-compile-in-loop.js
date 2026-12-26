// Count the lines with an error code. V8 caches compiled patterns by their text, so this measures the lookup and not a compilation.
const N = 200000;

function makeInput(n) {
  return [Array.from({ length: n }, (_, index) => (index % 3 ? `ok ${index}` : `error E${index}`))];
}

function before(lines) {
  let errors = 0;
  for (const line of lines) {
    const code = new RegExp('E\\d+');
    if (code.test(line)) errors += 1;
  }
  return errors;
}

function after(lines) {
  const code = /E\d+/;
  let errors = 0;
  for (const line of lines) {
    if (code.test(line)) errors += 1;
  }
  return errors;
}

module.exports = { N, makeInput, before, after };
