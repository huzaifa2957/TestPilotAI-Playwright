// Keeps the whole test stack running (for codegen, MCP and the AI agents) until Ctrl+C.
import { spawnSync } from 'node:child_process';
spawnSync('npx playwright test --project=serve --reporter=line', {
  stdio: 'inherit',
  shell: true,
  env: { ...process.env, E2E_SERVE: '1' },
});
