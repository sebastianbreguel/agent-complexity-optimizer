export function normalize(values: number[], allowed: string[], rows: Row[]) {
  for (const row of rows) {
    const share = row.value / Math.max(...values); // expect: invariant-work-in-loop
    const isAllowed = new Set(allowed).has(row.id); // expect: invariant-work-in-loop
    const top = Math.max(...row.values);
    const own = new Set(row.tags);
    print(share, isAllowed, top, own);
  }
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

export function shares(rows: Row[], values: number[]) {
  for (const row of rows) {
    // share of max(values)
    print(row.value / Math.max(...values)); // expect: invariant-work-in-loop
  }
}
