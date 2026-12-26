// One pass after another: the second callback starts where the first one ends.
export function names(rows: Row[]) {
  return rows.map((row) => {
    return row.name;
  }).filter((name) => name.length > 0).map((name) => name.trim());
}

export function hasLongName(rows: Row[]) {
  return rows.map(
    (row) => row.name,
  ).some((name) => name.length > 80);
}

export function tagged(rows: Row[]) {
  return rows.map(({
    id,
    name,
  }) => {
    return { id, name };
  }).filter((row) => row.id > 0);
}

export function saved(rows: Row[], listeners: Listener[]) {
  rows.forEach((row) => save({
    id: row.id,
  }).then((id) => listeners.forEach((listener) => listener(id)))); // expect: nested-loop
}

export function shared(rows: Row[], roles: Role[]) {
  return rows.map(({
    id,
  }) => {
    return roles.filter((role) => role.owner === id); // expect: nested-loop
  });
}

export function flattened(rows: Row[], extra: Row[]) {
  return [
    rows.map((row) => {
      return row.name;
    }),
    extra.map((row) => row.name),
  ].filter((names) => names.length > 0);
}
