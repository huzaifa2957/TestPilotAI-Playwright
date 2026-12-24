// spec: specs/projects-and-auth.plan.md
// seed: tests/ai/seed.spec.ts
import { test, expect } from '../../fixtures/test';
import { unique } from '../../utils/data';

test.describe('Projects', () => {
  test.use({ signedIn: true });

  test('Create a project', async ({ page, workspace }) => {
    // healed: a fixed name made the test fail on every second run (names are unique per user)
    const name = unique('AI project');
    await workspace.goto();

    // 1. Click '+ New project'
    await page.locator('button:has-text("+ New project")').click();
    await expect(page.getByRole('dialog', { name: 'New project' })).toBeVisible();

    // 2. Enter a unique name and the description 'Created by the AI agent'
    await page.locator('#f-name').fill(name);
    await page.locator('#f-description').fill('Created by the AI agent');

    // 3. Click 'Create project'
    await page.locator('button:has-text("Create project")').click();
    await expect(page.getByRole('heading', { name: 'API Setup' })).toBeVisible();
    await expect(page.getByRole('button', { name: `Project ${name}` })).toBeVisible();

    // 4. Click 'Workspace' in the breadcrumb
    await page.locator('nav[aria-label=Breadcrumb] a').click();
    await expect(page.getByRole('row', { name: `${name} Created by the AI agent` })).toBeVisible();
  });
});
