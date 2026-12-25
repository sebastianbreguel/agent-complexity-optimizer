export function firstMatch(users: User[]) {
  const owner = users.filter((user) => user.isOwner)[0]; // expect: full-scan-for-first
  if (users.filter((user) => user.active).length > 0) { // expect: full-scan-for-first
    print(owner);
  }
  const active = users.filter((user) => user.active).length;
  const second = users.filter((user) => user.active)[1];
  return [users.find((user) => user.isOwner), active, second];
}
