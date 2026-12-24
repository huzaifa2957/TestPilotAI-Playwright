import { test } from '@playwright/test';
import { WEB_URL } from '../../utils/env';

/** Only runs through "npm run serve": waits so the web servers stay up. */
test('servers are running', async () => {
  test.setTimeout(0);
  console.log(`\nTest stack is up: ${WEB_URL} (Ctrl+C to stop)`);
  await new Promise(() => undefined);
});
