// spec: specs/projects-and-auth.plan.md
// seed: tests/ai/seed.spec.ts
import { test, expect } from '../../fixtures/test';
import { unique } from '../../utils/data';

test.describe('Projects', () => {
  test.use({ signedIn: true });

  test('Refuse a duplicate project name', async ({ page, workspace }) => {
    // healed: a fixed name made the test fail on every second run (names are unique per user)
    const name = unique('AI project');
    await workspace.goto();

    // 1. Create a project with a unique name and return to the Workspace
    await page.locator('button:has-text("+ New project")').click();
    await page.locator('#f-name').fill(name);
    await page.locator('button:has-text("Create project")').click();
    await page.locator('nav[aria-label=Breadcrumb] a').click();

    // 2. Open the dialog again and submit the same name
    await page.locator('button:has-text("+ New project")').click();
    await page.locator('#f-name').fill(name);
    await page.locator('button:has-text("Create project")').click();
    await expect(page.getByText('A project with this name already exists')).toBeVisible();
    await expect(page.getByRole('dialog', { name: 'New project' })).toBeVisible();
  });
});
