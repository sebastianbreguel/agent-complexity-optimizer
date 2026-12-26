const FONTS = { virgil: 1, helvetica: 2 };

export function hasField(record: Record<string, string>, field: string) {
  return Object.keys(record).includes(field); // expect: key-list-for-lookup
}

export function isMissing(record: Record<string, string>, field: string) {
  return Object.keys(record.values).indexOf(field) === -1; // expect: key-list-for-lookup
}

export function isOnline(sessions: Map<string, Session>, id: string) {
  if (Array.from(sessions.keys()).includes(id)) return true; // expect: key-list-for-lookup
  return [...sessions.keys()].includes(id); // expect: key-list-for-lookup
}

export function knownIds(ids: string[], byId: Record<string, User>) {
  return ids.filter((id) => Object.keys(byId).includes(id)); // expect: key-list-for-lookup
}

export function isFont(name: string) {
  return Object.keys(FONTS).includes(name);
}

export function position(record: Record<string, string>, field: string) {
  return Object.keys(record).indexOf(field);
}

export function hasValue(record: Record<string, string>, value: string) {
  return Object.values(record).includes(value);
}

export function fields(record: Record<string, string>) {
  return Object.keys(record).filter((field) => record[field].includes("x"));
}

const SIZES = new Map([["small", 1]]);

export function isSize(size: string) {
  return [...SIZES.keys()].includes(size) || Array.from(SIZES.keys()).includes(size);
}

enum Theme {
  Light = "light",
  Dark = "dark",
}

export function isTheme(name: string) {
  return Object.keys(Theme).includes(name);
}
