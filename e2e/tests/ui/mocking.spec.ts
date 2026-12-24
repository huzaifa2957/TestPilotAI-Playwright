import { test, expect } from '../../fixtures/test';
import { API_URL } from '../../utils/env';

const PROJECTS = `${API_URL}/api/projects`;
const row = (id: number, name: string, status: string, covered: number, total: number) => ({
  id,
  name,
  description: `Mocked project ${id}`,
  status,
  exercised_operations: { covered, total },
  created_at: '2026-12-01T10:00:00Z',
});

test.describe('Network interception and mocking', { tag: ['@regression', '@mock'] }, () => {
  test.use({ signedIn: true });

  test('TC-MOCK-01 workspace renders a mocked project list', async ({ page, workspace }) => {
    await page.route(PROJECTS, (route) =>
      route.fulfill({ json: [row(1, 'Alpha', 'tested', 7, 7), row(2, 'Beta', 'spec_valid', 0, 12), row(3, 'Gamma', 'no_spec', 0, 0)] }),
    );
    await workspace.goto();
    await expect(workspace.rows).toHaveCount(3);
    await expect(workspace.row('Alpha')).toContainText('Tested');
    await expect(workspace.row('Beta')).toContainText('0/12');
    await expect(workspace.row('Gamma')).toContainText('No specification');
  });

  test('TC-MOCK-02 server error is shown to the user', async ({ page, workspace }) => {
    await page.route(PROJECTS, (route) => route.fulfill({ status: 500, json: { detail: 'Database unavailable' } }));
    await workspace.goto();
    await expect(workspace.errorAlert).toHaveText('Database unavailable');
  });

  test('TC-MOCK-03 lost connection is shown to the user', async ({ page, workspace }) => {
    await page.route(PROJECTS, (route) => route.abort('connectionrefused'));
    await workspace.goto();
    await expect(workspace.errorAlert).toHaveText('Cannot reach the server');
  });

  test('TC-MOCK-04 slow response shows the loading state first', async ({ page, workspace }) => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    await page.route(PROJECTS, async (route) => {
      await gate;
      await route.fulfill({ json: [] });
    });
    await workspace.goto();
    await expect(page.getByText('Loading…')).toBeVisible();
    release();
    await expect(page.getByText('Loading…')).toBeHidden();
    await expect(workspace.emptyState).toBeVisible();
  });

  test('TC-MOCK-05 real response is modified on its way to the page', async ({ page, workspace, project }) => {
    await page.route(PROJECTS, async (route) => {
      const response = await route.fetch();
      const projects = await response.json();
      for (const p of projects) if (p.id === project.id) p.description = 'Changed by the test';
      await route.fulfill({ response, json: projects });
    });
    await workspace.goto();
    await expect(workspace.row(project.name)).toContainText('Changed by the test');
  });

  test('TC-MOCK-06 LLM option is sent and a fallback warning is shown', async ({ page, newSession, results, readyProject }) => {
    const warning = 'LLM generation failed; the session continued with schema rules.';
    await page.route('**/api/sessions/*/summary', async (route) => {
      const response = await route.fetch();
      await route.fulfill({ response, json: { ...(await response.json()), warnings: [warning] } });
    });
    await newSession.goto(readyProject.id);
    await newSession.chooseCategories('Positive');
    await newSession.llm.check();
    let sent: Record<string, boolean> | undefined;
    // The run itself is started without the LLM, so no paid service is ever called.
    await page.route('**/api/projects/*/sessions', async (route) => {
      if (route.request().method() !== 'POST') return route.continue();
      const data = route.request().postDataJSON();
      sent = data.strategies;
      await route.continue({ postData: { ...data, strategies: { schema_rules: true, llm: false } } });
    });
    await newSession.startAndWait();
    expect(sent).toEqual({ schema_rules: true, llm: true });
    await expect(results.page.getByText(warning)).toBeVisible();
  });
});
