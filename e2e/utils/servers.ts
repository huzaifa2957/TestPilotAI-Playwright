import { randomBytes } from 'node:crypto';
import path from 'node:path';
import { API_URL, BOOKSTORE_URL, WEB_URL } from './env';

const root = path.resolve(__dirname, '..', '..');
const python = process.env.E2E_PYTHON ?? 'python';
const quoted = python.includes(' ') ? `"${python}"` : python;
const database =
  process.env.E2E_DATABASE_URL ?? 'postgresql+psycopg://postgres:postgres@localhost:5432/testpilot_e2e';

/** Settings of the backend under test: throwaway keys, own database, no real LLM keys. */
const backendEnv = {
  DATABASE_URL: database,
  TEST_DATABASE_URL: database,
  JWT_SECRET: randomBytes(48).toString('base64url'),
  JWT_EXPIRE_MINUTES: '240',
  APP_ENCRYPTION_KEY: `${randomBytes(32).toString('base64url')}=`,
  CORS_ORIGINS: WEB_URL,
  GEMINI_API_KEY: '',
  GROQ_API_KEY: '',
};

// A leftover server could hide a change in the app, so reuse is opt-in (E2E_REUSE=1, with "npm run serve").
const common = { reuseExistingServer: !!process.env.E2E_REUSE, timeout: 120_000, stdout: 'ignore', stderr: 'pipe' } as const;
const port = (url: string) => new URL(url).port;

/** The three processes Playwright starts before the run and stops after it. */
export const servers = [
  {
    ...common,
    name: 'bookstore API',
    command: `${quoted} -m uvicorn app:app --port ${port(BOOKSTORE_URL)}`,
    cwd: path.join(root, 'demo_target_api'),
    url: `${BOOKSTORE_URL}/__health`,
  },
  {
    ...common,
    name: 'TestPilot backend',
    command:
      `${quoted} ../e2e/scripts/reset_db.py && ${quoted} -m alembic upgrade head && ` +
      `${quoted} -m uvicorn app.main:app --port ${port(API_URL)}`,
    cwd: path.join(root, 'backend'),
    url: `${API_URL}/health`,
    env: { ...(process.env as Record<string, string>), ...backendEnv },
  },
  {
    ...common,
    name: 'TestPilot frontend',
    command:
      'npx vite build --outDir ../e2e/.app-dist --emptyOutDir --logLevel warn && ' +
      `npx vite preview --outDir ../e2e/.app-dist --port ${port(WEB_URL)} --strictPort`,
    cwd: path.join(root, 'frontend'),
    url: WEB_URL,
    env: { ...(process.env as Record<string, string>), VITE_API_URL: API_URL },
  },
];
