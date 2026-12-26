// Callbacks whose types or parameters keep them off the line of the call.
export const byId = (users: User[]) =>
  users.reduce<Record<string, User>>((acc, user) => ({ ...acc, [user.id]: user }), {}); // expect: quadratic-accumulation

export function labels(users: User[]) {
  return users.reduce<Record<string, string[]>>((acc, user) => {
    return {
      ...acc, // expect: quadratic-accumulation
      [user.id]: user.labels,
    };
  }, {});
}

export function allTags(posts: Post[]) {
  return posts.reduce(
    (tags, post) => [...tags, ...post.tags], // expect: quadratic-accumulation
    [] as string[],
  );
}

export function permissions(forms: Form[]) {
  return forms.reduce<Permission[]>(
    (
      collected,
      { id, permissions },
    ) => {
      if (!id) return collected;
      return [...collected, ...permissions]; // expect: quadratic-accumulation
    },
    [],
  );
}

export function ranges(rows: Row[]) {
  return rows.reduce<number[]>(
    (acc, row) => {
      for (const cell of row.cells) acc.push(cell.end); // the cells of this row
      return acc;
    },
    [],
  );
}

export function merged(rows: Row[], defaults: Row) {
  return rows.map<Row>(
    (row) => ({ ...defaults, ...row }),
  );
}

export function pairs(users: User[], roles: Role[]) {
  return users.flatMap<string>(
    (user) => roles.map((role) => `${user.id}:${role.id}`), // expect: nested-loop
  );
}

export function handled(rows: Row[], total: number) {
  return rows.reduce(
    addRow,
    total,
  );
}

export async function loadAll(chunks: string[][], ids: string[], db: Db) {
  await Promise.all(
    chunks.map(
      (chunk) => db.query(chunk),
    ),
  );
  return Promise.all(
    ids.map(
      (id) => db.query(id), // expect: io-or-query-in-loop
    ),
  );
}

export function settings(inputs: Input[]) {
  let data: Record<string, string> = {};
  for (const input of inputs) {
    data = { // expect: quadratic-accumulation
      ...data,
      [input.name]: input.value,
    };
  }
  return data;
}

export function selected(options: Option[]) {
  let values: string[] = [];
  for (const option of options) {
    values = [ // expect: quadratic-accumulation
      ...values,
      option.value,
    ];
  }
  return values;
}

export function moved(rows: Row[], current: Row) {
  let last = current;
  for (const row of rows) {
    last = {
      ...row,
      parent: current.id,
    };
  }
  return last;
}

export function renamed(state: State, name: string) {
  state = {
    ...state,
    name,
  };
  return state;
}

export function withDefaults(rows: Row[], strict: boolean) {
  for (let row of rows) {
    row = { ...row, strict }; // copies one row
    let options = { id: row.id };
    if (strict) options = { ...options, retries: 0 };
    if (row.parent) {
      options = {
        ...options,
        parent: row.parent,
      };
    }
    save(row, options);
  }
}

export function reassigned(rows: Row[]) {
  const ids = rows.reduce((acc, row) => {
    acc = [...acc, row.id]; // expect: quadratic-accumulation
    return acc;
  }, []);
  const byId = rows.reduce((acc, row) => {
    acc = {
      ...acc, // expect: quadratic-accumulation
      [row.id]: row,
    };
    return acc;
  }, {});
  const cells = rows.reduce((acc, row) => {
    acc = acc.concat(row.cells); // expect: quadratic-accumulation
    return acc;
  }, []);
  return { ids, byId, cells };
}

export function uniqueRows(rows: Row[]) {
  return rows.reduce<string[]>(
    (acc, row) => {
      if (!acc.includes(row.id)) acc.push(row.id); // expect: membership-in-loop
      return acc;
    },
    [],
  );
}

export function uniqueTags(posts: Post[]) {
  return posts.map((post) =>
    post.tags.reduce<string[]>((acc, tag) => {
      if (!acc.includes(tag)) acc.push(tag); // the tags of one post
      return acc;
    }, []),
  );
}

export function grouped(rows: Row[]) {
  return rows.reduce<Group[]>((groups, row) => {
    const group = groups.find((g) => g.day === row.day); // expect: nested-loop
    if (group) group.rows.push(row);
    else groups.push({ day: row.day, rows: [row] });
    return groups;
  }, []);
}

export function shared(rows: Row[]) {
  return rows.reduce<string[]>(
    (common, row) => common.filter((tag) => row.tags.includes(tag)), // fewer each time
    rows[0].tags,
  );
}

export function firstOfEachDay(rows: Row[]) {
  return rows.reduce<Row[]>((kept, row) => {
    if (kept.every((other) => other.day !== row.day)) kept.push(row); // expect: nested-loop
    return kept;
  }, []);
}
