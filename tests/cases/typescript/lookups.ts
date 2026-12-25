export async function oneLine(ids: string[], repo: Repo) {
  for (const id of ids) { await repo.findOne(id); } // expect: io-or-query-in-loop
}

export function withOrders(users: User[], orders: Order[]) {
  return users.filter((u) => orders.some((o) => o.userId === u.id)); // expect: repeated-scan
}

export function ordersByUser(users: User[], orders: Order[]) {
  return users.map((u) => orders.filter((o) => o.userId === u.id)); // expect: repeated-scan
}

export function ownItems(users: User[]) {
  return users.filter((u) => u.orders.some((o) => o.open));
}

export function chained(users: User[]) {
  return users.filter((u) => u.active).map((u) => u.name);
}

export function headerIsEvaluatedOnce(ids: string[], repo: Repo) {
  for (const row of repo.find(ids)) { console.log(row); }
}

export function cheapest(offers: Offer[]) {
  return offers.sort((a, b) => a.price - b.price)[0]; // expect: full-sort-for-top-k
}

export function bothSides(rows: Row[], operator: string) {
  for (const row of rows) {
    for (let side = 0; side < 2; side++) {
      console.log(row, side, "=!<>".indexOf(operator));
    }
  }
}
