// Format a column of prices.
const N = 20000;

function makeInput(n) {
  return [Array.from({ length: n }, (_, index) => index * 1.37), 'es-CL'];
}

function before(prices, locale) {
  return prices.map((price) => new Intl.NumberFormat(locale).format(price));
}

function after(prices, locale) {
  const formatter = new Intl.NumberFormat(locale);
  return prices.map((price) => formatter.format(price));
}

module.exports = { N, makeInput, before, after };
