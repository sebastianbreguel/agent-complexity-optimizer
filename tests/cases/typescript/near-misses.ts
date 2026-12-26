// Code that looks like a finding and isn't, next to the version that is.

export function fixedCollections(users: User[], shared: number[]) {
  for (const user of users) {
    for (const size of SIZES) {
      print(user, size);
    }
    for (const side of ['left', 'right']) {
      print(user, side);
    }
    for (const id of [...shared]) { // expect: nested-loop
      print(user, id);
    }
    for (const id of [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]) { // expect: nested-loop
      print(user, id);
    }
    for (let attempt = 0; attempt < 3; attempt++) {
      print(user, attempt);
    }
    SIZES.map((size) => print(user, size));
    ['left', 'right'].map((side) => print(user, side));
    shared.map((id) => print(user, id)); // expect: nested-loop
    Object.values(user.tags).forEach((tag) => print(tag));
  }
}

export async function batches(chunks: Order[][], orders: Order[]) {
  for (const chunk of chunks) {
    await db.query(chunk);
  }
  for (let start = 0; start < orders.length; start += batchSize) {
    await db.query(orders.slice(start, start + batchSize));
  }
  for (const order of orders) {
    await db.query(order.id); // expect: io-or-query-in-loop, await-in-loop
  }
}

export function lookups(rows: Row[], idsByRow: Lookup, message: string, picked: string[]) {
  for (const row of rows) {
    if (idsByRow.includes(row.id) || message.includes(row.id) || row.name.trim().includes(row.id)) {
      print(row);
    }
    if (picked.includes(row.id)) { // expect: membership-in-loop
      print(row);
    }
  }
}

export function countedOnce(rows: Row[], values: number[]) {
  let text = '';
  text += rows.length;
  const rest = values.slice(1);
  const top = Math.max(...values);
  // for (const row of rows) { picked.includes(row.id) }
  return rows.map((row) => row.value / Math.max(...row.values)).concat(rest, top, text);
}

export function theRest(positions: number[], rows: Row[]) {
  for (const position of positions) {
    for (const next of rows.slice(position)) { // expect: nested-loop
      print(next);
    }
  }
}

export function ownData(rows: Row[], groups: Group[]) {
  for (const row of rows) {
    for (const cell of load(row.id)) {
      print(cell);
    }
    for (const cell of groups[row.id]) {
      print(cell);
    }
    this.last = row.previous;
    for (const old of this.last) { // expect: nested-loop
      print(old);
    }
  }
}

export function chained(users: User[], orders: Order[], groups: Group[]) {
  users.forEach((user) => {
    print(user.tags.filter((tag) => tag.active).length, orders.length);
    orders.map((order) => print(user, order)); // expect: nested-loop
    groups[0].members.forEach((member) => print(user, member)); // expect: nested-loop
    user
      .tags
      .map((tag) => print(tag));
    print(users.length > 3 ? user : null);
  });
  for (const user of users) print(user);
  orders.forEach((order) => print(order));
  for (const user of users) { print(user); } orders.forEach((order) => print(order));
}

export async function pages(cursor: string, tries: number, orders: Order[]) {
  while (tries < 3) {
    for (const order of orders) {
      print(order);
    }
    tries++;
  }
  for (const attempt of attempts) {
    for (const order of orders) {
      print(attempt, order);
    }
  }
  orders.map(async (batch) => db.query(batch));
  for (const order of orders) {
    const found = await Promise.all(order.lines.map((line) => load(line)));
    return db.query(found);
  }
}

export function notAComponent(Rows: Row[]) {
  function Inner() {
    return Rows;
  }
  return Inner;
}

export function Store() {
  function Inner() {
    return 1;
  }
  return Inner;
}

export async function rounds(url: string, orders: Order[], tries: number, queue: string[], values: number[]) {
  for (let attempt = 0; attempt < tries; attempt++) {
    await db.query(url);
  }
  while (tries > 0) {
    tries -= new PrismaClient().size;
  }
  let parts: string[] = [];
  for (const side of ['left', 'right']) {
    await db.query(side);
    parts = [...parts, side];
    print(queue.shift(), Math.max(...values));
  }
  for (const order of orders) {
    const own = load(order.id);
    print(Math.max(...own), this.message.includes(order.id), url.toLowerCase().includes(order.id));
    for (const id of [1, 2].concat(values)) { // expect: nested-loop
      print(id);
    }
  }
  print(orders.map((order) => order.id).concat(Math.max(...values)));
  print(orders.map((order) => values.map((value) => value * order.size))); // expect: nested-loop
  for (const order of orders) {
    if (order.last) {
      return order.size / Math.max(...values);
    }
  }
}

export function height(node: TreeNode, level: number): number {
  return Math.max(height(node.left, level + 1), height(node.right, level + 1));
}

export function renderTree(node: TreeNode, indent: number): string {
  const { left, right } = node;
  return renderTree(left, indent + 2) + node.label + renderTree(right, indent + 2);
}

export function receipts(orders: Order[]) {
  for (const order of orders) {
    const formatter = new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: order.currency,
    });
    print(formatter.format(order.total));
    print(order.total.toLocaleString('en-US', {
      currency: order.currency,
    }));
    const fixed = new Intl.NumberFormat('en-US', { // expect: construct-in-loop
      style: 'percent',
    });
    print(fixed.format(order.discount));
  }
}

export function groupPeaks(groups: Group[]) {
  return groups.map(({
    values,
  }) => {
    return Math.max(...values);
  });
}

export function itemsOnOneLine(orders: Order[]) {
  for (const order of orders) order.items.forEach((item) => print(item));
  for (const order of orders) { order.items.forEach((item) => print(item)); }
}

export function tenRounds(rows: Row[]) {
  for (const row of rows) {
    for (let digit = 0; digit < 10; digit++) {
      print(row, digit);
    }
  }
}

// The scanner keeps reading after an odd `quote in a comment, a regex or a nested template.
xs.map((x) => xs.map((y) => visit(x, y))); // expect: nested-loop
/// handle.spawn(async { /* ... */ });
xs.map((x) => xs.map((y) => visit(x, y))); // expect: nested-loop
const IMPORTS = [
  /^`{3}import [\w{}/*\s,]+ from/gm,
];
xs.map((x) => xs.map((y) => visit(x, y))); // expect: nested-loop
const COOKIE_NAME = /^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$/;
xs.map((x) => xs.map((y) => visit(x, y))); // expect: nested-loop
const usage = `Example: ${bold(
  `${name}=https://example.com/r`
)}`;
xs.map((x) => xs.map((y) => visit(x, y))); // expect: nested-loop
const MARKS = [/`/g, 1];
xs.map((x) => xs.map((y) => visit(x, y))); // expect: nested-loop
const isQuoted = (text: string) => /^[`]/.test(text);
xs.map((x) => xs.map((y) => visit(x, y))); // expect: nested-loop
function hasMark(text: string) {
  return /[`]/.test(text);
}
xs.map((x) => xs.map((y) => visit(x, y))); // expect: nested-loop

export function shares(rows: Row[], all: number[]) {
  for (const row of rows) {
    print(row.done! / all.reduce((sum, n) => sum + n, 0) / 2); // expect: nested-loop
  }
}

export function pairsWithNotes(xs: number[], ys: number[]) {
  for (const x /* outer */ of xs) {
    for (const y /* inner */ of ys) { // expect: nested-loop
      visit(x, y);
    }
  }
}

export function Notes({ xs }) {
  return <ul>{/*
    {xs.map((x) => xs.map((y) => <li>{x + y}</li>))}
  */}</ul>;
}
