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

export async function cachedText(path: string, cached: string) {
  return cached || readFileSync(path); // expect: blocking-call-in-async
}
