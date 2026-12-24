import { test as setup, expect } from '@playwright/test';
import { mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { SignInPage } from '../../pages/sign-in.page';
import { TestPilotApi, body } from '../../utils/api-client';
import { newCredentials } from '../../utils/data';
import { AUTH_FILE, TOKEN_KEY } from '../../utils/env';

/** Signs in once through the real UI and saves the session for all signed-in tests. */
setup('sign in and save the session', async ({ page, request }) => {
  const user = newCredentials();
  await body(await new TestPilotApi(request).register(user), 201);

  const signIn = new SignInPage(page);
  await signIn.goto();
  await signIn.signIn(user.email, user.password);
  await page.waitForURL('**/workspace');

  const token = await page.evaluate((key) => sessionStorage.getItem(key), TOKEN_KEY);
  expect(token).toBeTruthy();
  mkdirSync(path.dirname(AUTH_FILE), { recursive: true });
  writeFileSync(AUTH_FILE, JSON.stringify({ email: user.email, token }));
});
