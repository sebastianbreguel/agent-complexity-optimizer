import { execSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { readFile } from 'node:fs/promises';

export async function handler(path: string) {
  const text = readFileSync(path); // expect: blocking-call-in-async
  const status = execSync('git status'); // expect: blocking-call-in-async
  const other = await readFile(path);
  return existsSync(path) ? [text, status, other] : [];
}

app.get('/report', async (req, res) => {
  const text = readFileSync(req.query.path); // expect: blocking-call-in-async
  res.send(text);
});

export function loadConfig(path: string) {
  return readFileSync(path);
}

export function prices(rows: Row[], locale: string, options: Options) {
  const format = new Intl.NumberFormat(locale);
  return rows.map((row) => {
    const formatter = new Intl.NumberFormat(locale, options); // expect: construct-in-loop
    const label = row.price.toLocaleString('en-US'); // expect: construct-in-loop
    return [formatter.format(row.price), label, format.format(row.price), String(row.price)];
  });
}

export function otherVariable(rows: Row[], $row: string) {
  return rows.map((row) => new Intl.NumberFormat($row).format(row.price)); // expect: construct-in-loop
}

export function perLocale(locales: string[], names: string[], locale: string) {
  names.sort((a, b) => a.localeCompare(b, locale)); // expect: construct-in-loop
  names.sort((a, b) => a.localeCompare(b));
  return locales.map((each) => new Intl.NumberFormat(each));
}

export function normalize(values: number[], allowed: string[], rows: Row[]) {
  for (const row of rows) {
    const share = row.value / Math.max(...values); // expect: invariant-work-in-loop
    const isAllowed = new Set(allowed).has(row.id); // expect: invariant-work-in-loop
    const top = Math.max(...row.values);
    const own = new Set(row.tags);
    print(share, isAllowed, top, own);
  }
}

export function firstMatch(users: User[]) {
  const owner = users.filter((user) => user.isOwner)[0]; // expect: full-scan-for-first
  if (users.filter((user) => user.active).length > 0) { // expect: full-scan-for-first
    print(owner);
  }
  const active = users.filter((user) => user.active).length;
  const second = users.filter((user) => user.active)[1];
  return [users.find((user) => user.isOwner), active, second];
}

export function fib(n: number): number {
  return n < 2 ? n : fib(n - 1) + fib(n - 2); // expect: exponential-recursion
}

export function fibRemembered(n: number, memo: Map<number, number>): number {
  const known = memo.get(n);

  const value = known ?? fibRemembered(n - 1, memo) + fibRemembered(n - 2, memo);
  memo.set(n, value);
  return value;
}

export function depth(node: Node): number {
  return depth(node.left) + depth(node.right);
}

export async function cachedText(path: string, cached: string) {
  return cached || readFileSync(path); // expect: blocking-call-in-async
}

export function growing(rows: Row[], values: number[], fixed: number[]) {
  for (const row of rows) {
    print(row.value / Math.max(...values));

    values.push(row.value);
  }
  for (const row of rows) {
    print(row.value / Math.max(...fixed)); // expect: invariant-work-in-loop
  }
  fixed.push(1);
}

export function countdown(n: number): number {
  return n % 2 ? countdown(n - 1) : countdown(n - 2);
}
