import { randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import path from 'node:path';

const dir = path.resolve(__dirname, '..', 'test-data');

/** Loads a JSON test-data file. */
export const loadJson = <T>(file: string): T => JSON.parse(readFileSync(path.join(dir, file), 'utf8')) as T;

/** Loads a simple CSV file (header row, no quoted commas) as objects. */
export function loadCsv(file: string): Record<string, string>[] {
  const [head, ...rows] = readFileSync(path.join(dir, file), 'utf8').trim().split(/\r?\n/);
  const keys = head.split(',');
  return rows.map((row) => {
    const cells = row.split(',');
    return Object.fromEntries(keys.map((k, i) => [k, cells[i] ?? '']));
  });
}

/** A value that no other test uses, so parallel tests never collide. */
export const unique = (prefix: string): string => `${prefix}-${randomUUID().slice(0, 8)}`;

export interface Credentials {
  fullName: string;
  email: string;
  password: string;
}

export const newCredentials = (): Credentials => ({
  fullName: 'E2E Test User',
  email: `${unique('user')}@example.com`,
  password: 'Passw0rd-e2e',
});
