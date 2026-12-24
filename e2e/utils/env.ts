import { existsSync } from 'node:fs';
import path from 'node:path';

/** Addresses of the isolated test stack. The ports differ from the dev ports on purpose. */
const envFile = path.resolve(__dirname, '..', '.env');
if (existsSync(envFile)) process.loadEnvFile(envFile);

export const WEB_URL = 'http://localhost:5183';
export const API_URL = 'http://localhost:8100';
export const BOOKSTORE_URL = 'http://localhost:8101';
export const AUTH_FILE = path.resolve(__dirname, '..', '.auth', 'user.json');
export const TOKEN_KEY = 'testpilot.token';
export const SPECS_DIR = path.resolve(__dirname, '..', 'test-data', 'specs');
export const BOOKSTORE_SPEC = path.join(SPECS_DIR, 'bookstore.yaml');
