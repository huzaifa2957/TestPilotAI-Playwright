import { test, expect } from '../../fixtures/test';

/** Start state of the AI agents: signed in, on the workspace page. */
test.describe('Seed', () => {
  test.use({ signedIn: true });

  test('seed', async ({ workspace }) => {
    await workspace.goto();
    await expect(workspace.newProjectButton).toBeVisible();
  });
});
