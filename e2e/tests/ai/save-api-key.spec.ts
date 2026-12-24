// spec: specs/projects-and-auth.plan.md
// seed: tests/ai/seed.spec.ts
import { test, expect } from '../../fixtures/test';
import { unique } from '../../utils/data';

test.describe('Target authentication', () => {
  test.use({ signedIn: true });

  test('Save an API key', async ({ page, workspace }) => {
    // healed: a fixed name made the test fail on every second run (names are unique per user)
    const name = unique('AI project');
    await workspace.goto();

    // 1. Create a project and upload test-data/specs/bookstore.yaml
    await page.locator('button:has-text("+ New project")').click();
    await page.locator('#f-name').fill(name);
    await page.locator('button:has-text("Create project")').click();
    // healed: the form is reset when the project finishes loading, so wait until it is ready
    await expect(page.getByRole('button', { name: 'Save and explore' })).toBeEnabled();
    const fileChooserPromise = page.waitForEvent('filechooser');
    await page.locator('text=Drop a specification file here').click();
    const fileChooser = await fileChooserPromise;
    await fileChooser.setFiles(['test-data/specs/bookstore.yaml']);
    await expect(page.getByText('Uploaded and valid')).toBeVisible();

    // 2. Enter the environment name 'local' and base URL http://localhost:8101
    await page.locator('#f-environment-name').fill('local');
    await page.locator('#f-base-url').fill('http://localhost:8101');

    // 3. Choose the type 'API key', name 'X-API-Key' and key 'demo-key-123456'
    await page.locator('#f-auth-type').selectOption('api_key');
    await page.locator('#f-name').fill('X-API-Key');
    await page.locator('#f-api-key').fill('demo-key-123456');

    // 4. Click 'Save and explore'
    await page.locator('button:has-text("Save and explore")').click();
    await expect(page.getByText('Settings saved.')).toBeVisible();
    await expect(page.getByText('****3456')).toBeVisible();
    await expect(page.locator('#f-api-key')).toBeEmpty();
  });
});
