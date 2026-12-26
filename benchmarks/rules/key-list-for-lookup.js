// Ask a record with n fields whether it has one of them.
const N = 1000;

function makeInput(n) {
  const record = Object.fromEntries(Array.from({ length: n }, (_, index) => [`field${index}`, index]));
  return [record, `field${Math.floor(n / 2)}`];
}

function before(record, field) {
  return Object.keys(record).includes(field);
}

function after(record, field) {
  return Object.hasOwn(record, field);
}

module.exports = { N, makeInput, before, after };
