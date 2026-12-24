import { test, expect } from '../../fixtures/test';
import { API_URL } from '../../utils/env';

test.describe('Visual regression', { tag: ['@visual', '@regression'] }, () => {
  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
  });

  test('TC-VIS-01 sign-in page', async ({ page, signInPage }) => {
    await signInPage.goto();
    await expect(signInPage.submit).toBeVisible();
    await expect(page).toHaveScreenshot('sign-in.png');
  });

  test('TC-VIS-02 registration errors', async ({ page, registerPage }) => {
    await registerPage.goto();
    await registerPage.submit.click();
    await expect(registerPage.messages).toHaveCount(3);
    await expect(page).toHaveScreenshot('register-errors.png');
  });

  test('TC-VIS-03 landing page without the hero animation', async ({ page, landing }) => {
    await landing.goto();
    await expect(landing.heading).toBeVisible();
    await expect(page).toHaveScreenshot('landing.png', { mask: [landing.hero] });
  });

  test.describe('signed in', () => {
    test.use({ signedIn: true });

    test('TC-VIS-04 workspace with fixed data', async ({ page, workspace, topNav }) => {
      await page.route(`${API_URL}/api/projects`, (route) =>
        route.fulfill({
          json: [
            { id: 1, name: 'Bookstore', description: 'Demo API', status: 'tested', exercised_operations: { covered: 7, total: 7 }, created_at: '2026-12-01T10:00:00Z' },
            { id: 2, name: 'Petstore', description: '', status: 'no_spec', exercised_operations: { covered: 0, total: 0 }, created_at: '2026-12-01T09:00:00Z' },
          ],
        }),
      );
      await workspace.goto();
      await expect(workspace.rows).toHaveCount(2);
      await expect(page).toHaveScreenshot('workspace.png', { mask: [topNav.accountButton] });
    });

    test('TC-VIS-05 new-project dialog', async ({ workspace }) => {
      await workspace.goto();
      await workspace.openDialog();
      await expect(workspace.dialog).toHaveScreenshot('new-project-dialog.png');
    });
  });
});
