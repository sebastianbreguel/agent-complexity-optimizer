// What an inner loop walks: this iteration's own data, or the same collection every time.

export function ownData(orders: Order[], itemsByOrder: Map<string, Item[]>, labels: Record<string, string[]>) {
  for (const order of orders) {
    const items = itemsByOrder.get(order.id) ?? [];
    for (const item of items) {
      print(item);
    }
    for (const label of labels[order.id]) {
      print(label);
    }
    for (let i = 0; i < order.items.length; i++) {
      print(order.items[i]);
    }
    for (const item of loadItems(order)) {
      print(item);
    }
  }
}

export function sharedCollection(orders: Order[], users: User[]) {
  for (const order of orders) {
    const total = order.total;
    for (const user of users) { // expect: nested-loop
      print(user, total);
    }
  }
}

export function triangle(xs: number[]) {
  for (let i = 0; i < xs.length; i++) {
    for (let j = 0; j < i; j++) { // expect: nested-loop
      print(xs[i], xs[j]);
    }
  }
}

export function searchAfterNamedFilter(users: User[], orders: Order[]) {
  return users.filter(isActive).map((u) => orders.filter((o) => o.userId === u.id)); // expect: repeated-scan
}

export function searchInChainedCallback(users: User[], ids: string[]) {
  return users
    .filter((u) => u.active)
    .map((u) => ids.includes(u.id)); // expect: membership-in-loop
}

export function unique(ids: string[]) {
  return ids.filter((id, index, all) => all.indexOf(id) === index); // expect: membership-in-loop
}

export function drain(queue: number[]) {
  let rest = queue;
  while (rest.length > 0) {
    rest = rest.slice(1); // expect: list-shift-in-loop
  }
}

export function trimSign(terms: Term[]) {
  for (const term of terms) {
    let operator = term.operator;
    operator = operator.slice(1);
    print(operator);
  }
}

export function countByStatus(orders: Order[]) {
  return orders.reduce((acc, order) => Object.assign({}, acc, { [order.id]: order.status }), {}); // expect: quadratic-accumulation
}

export function pathSearch(paths: string[], allowedPath: string, types: string[]) {
  for (const path of paths) {
    if (allowedPath.includes(path) || ['a', 'b'].includes(path)) {
      print(path);
    }
    if (types.includes(path)) { // expect: membership-in-loop
      print(path);
    }
  }
}
