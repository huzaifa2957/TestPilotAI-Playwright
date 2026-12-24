import { test, expect } from '../../fixtures/test';

test.describe('Landing page and navigation', { tag: '@regression' }, () => {
  test.beforeEach(async ({ landing }) => {
    await landing.goto();
  });

  test('TC-NAV-01 shows the main content', { tag: ['@smoke', '@mobile'] }, async ({ page, landing }) => {
    await expect(page).toHaveTitle(/TestPilot AI/);
    await expect(landing.heading).toHaveText('Every endpoint tested, in the order your API expects.');
    await expect(landing.signInLink).toBeVisible();
    await expect(landing.steps).toHaveCount(4);
    await expect(landing.features).toHaveCount(9);
  });

  test('TC-NAV-02 section links scroll to their section', async ({ page, landing }) => {
    await landing.jumpTo('Features');
    await expect(page).toHaveURL(/#features$/);
    await expect(page.locator('#features h2')).toBeInViewport();
  });

  test('TC-NAV-03 browser back, forward and reload keep the right page', async ({ page, landing, signInPage }) => {
    await landing.signInLink.click();
    await expect(page).toHaveURL(/\/signin$/);
    await signInPage.createAccountLink.click();
    await expect(page).toHaveURL(/\/register$/);
    await page.goBack();
    await expect(signInPage.heading).toHaveText('Sign in');
    await page.goForward();
    await expect(page).toHaveURL(/\/register$/);
    await page.reload();
    await expect(page.getByRole('heading', { name: 'Create account' })).toBeVisible();
  });

  test('TC-NAV-04 unknown address returns to the landing page', async ({ page, landing }) => {
    await page.goto('/no-such-page');
    await expect(page).toHaveURL('/');
    await expect(landing.getStartedLink).toBeVisible();
  });

  test('TC-NAV-05 GitHub link opens in a new tab', async ({ page, context }) => {
    // The external site is stubbed: only the link itself is under test.
    await context.route('https://github.com/**', (route) => route.fulfill({ contentType: 'text/html', body: 'stub' }));
    const popup = page.waitForEvent('popup');
    await page.getByRole('link', { name: 'GitHub repository' }).click();
    await expect(await popup).toHaveURL(/github\.com/);
  });
});
