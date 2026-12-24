// spec: specs/projects-and-auth.plan.md
// seed: tests/ai/seed.spec.ts
import { test, expect } from '../../fixtures/test';
import { unique } from '../../utils/data';

test.describe('Target authentication', () => {
  test.use({ signedIn: true });

  test('Require both Basic credentials', async ({ page, workspace }) => {
    // healed: a fixed name made the test fail on every second run (names are unique per user)
    const name = unique('AI project');
    await workspace.goto();

    // 1. Create a project
    await page.locator('button:has-text("+ New project")').click();
    await page.locator('#f-name').fill(name);
    await page.locator('button:has-text("Create project")').click();
    // healed: the form is reset when the project finishes loading, so wait until it is ready
    await expect(page.getByRole('button', { name: 'Save and explore' })).toBeEnabled();

    // 2. Choose the type 'Basic' and click 'Save and explore'
    await page.locator('#f-auth-type').selectOption('basic');
    await page.locator('button:has-text("Save and explore")').click();
    await expect(page.getByText('Username is required')).toBeVisible();
    await expect(page.getByText('Password is required')).toBeVisible();
    await expect(page.getByText('Base URL is required')).toBeVisible();
  });
});
