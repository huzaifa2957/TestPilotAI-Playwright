import { test, expect } from '../../fixtures/test';
import { TOKEN_KEY } from '../../utils/env';

test.describe('Sign in and session', { tag: '@regression' }, () => {
  test('TC-AUTH-01 valid credentials open the workspace', { tag: '@smoke' }, async ({ page, signInPage, workspace, freshUser }) => {
    await signInPage.goto();
    const response = await signInPage.signInAndWait(freshUser.email, freshUser.password);
    expect(response.status()).toBe(200);
    await page.waitForURL('**/workspace');
    await expect(workspace.heading).toHaveText('Workspace');
    await expect(workspace.emptyState).toBeVisible();
  });

  test('TC-AUTH-02 wrong password shows a generic error and clears the field', async ({ signInPage, freshUser }) => {
    await signInPage.goto();
    const response = await signInPage.signInAndWait(freshUser.email, 'Wrong-pass-1');
    expect(response.status()).toBe(401);
    await expect(signInPage.errorAlert).toHaveText('Invalid email or password');
    await expect(signInPage.password).toHaveValue('');
    await expect(signInPage.email).toHaveValue(freshUser.email);
  });

  test('TC-AUTH-03 empty form shows both field errors and sends nothing', async ({ page, signInPage }) => {
    let calls = 0;
    page.on('request', (r) => r.url().includes('/api/auth/login') && calls++);
    await signInPage.goto();
    await signInPage.submit.click();
    await expect(signInPage.fieldErrors('f-email')).toHaveText('Email is required');
    await expect(signInPage.fieldErrors('f-password')).toHaveText('Password is required');
    await expect(signInPage.email).toHaveAttribute('aria-invalid', 'true');
    expect(calls).toBe(0);
  });

  test('TC-AUTH-04 fifth wrong password locks the account', async ({ signInPage, freshUser }) => {
    await signInPage.goto();
    for (let attempt = 1; attempt <= 4; attempt++) {
      const res = await signInPage.signInAndWait(freshUser.email, 'Wrong-pass-1');
      expect(res.status(), `attempt ${attempt}`).toBe(401);
      await expect(signInPage.submit).toBeEnabled();
    }
    const locked = await signInPage.signInAndWait(freshUser.email, 'Wrong-pass-1');
    expect(locked.status()).toBe(423);
    await expect(signInPage.errorAlert).toHaveText(/^Account locked until \d{2}:\d{2}/);

    // Even the right password is refused while the lock is active.
    await expect(signInPage.submit).toBeEnabled();
    expect((await signInPage.signInAndWait(freshUser.email, freshUser.password)).status()).toBe(423);
  });

  test('TC-AUTH-05 protected page asks for sign-in, then returns to it', async ({ page, signInPage, api, freshUser }) => {
    await api.login(freshUser);
    const own = await api.createProject('Deep link');
    await page.goto(`/projects/${own.id}/setup`);
    await expect(page).toHaveURL(/\/signin$/);
    await signInPage.signIn(freshUser.email, freshUser.password);
    await expect(page).toHaveURL(new RegExp(`/projects/${own.id}/setup$`));
  });

  test.describe('with the saved session', () => {
    test.use({ signedIn: true });

    test('TC-AUTH-06 saved session skips the sign-in page', { tag: ['@smoke', '@mobile'] }, async ({ page, workspace, topNav, session }) => {
      await page.goto('/signin');
      await expect(page).toHaveURL(/\/workspace$/);
      await expect(workspace.newProjectButton).toBeEnabled();
      await expect(topNav.accountButton).toContainText(session.email);
    });

    test('TC-AUTH-07 sign out clears the session', async ({ page, workspace, topNav }) => {
      await workspace.goto();
      await topNav.signOut();
      await expect(page).toHaveURL('/');
      expect(await page.evaluate((k) => sessionStorage.getItem(k), TOKEN_KEY)).toBeNull();
      await workspace.goto();
      await expect(page).toHaveURL(/\/signin$/);
    });

    test('TC-AUTH-08 rejected token sends the user to sign-in', async ({ page, workspace, signInPage }) => {
      await page.addInitScript((k) => {
        if (location.pathname === '/workspace') sessionStorage.setItem(k, 'not.a.token');
      }, TOKEN_KEY);
      await workspace.goto();
      // Two rejected requests redirect at the same time and one navigation is aborted,
      // so a retrying assertion is used here instead of waitForURL().
      await expect(page).toHaveURL(/\/signin$/);
      await expect(signInPage.heading).toHaveText('Sign in');
      expect(await page.evaluate((k) => sessionStorage.getItem(k), TOKEN_KEY)).toBeNull();
    });
  });
});
