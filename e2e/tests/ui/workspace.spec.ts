import { test, expect } from '../../fixtures/test';
import { unique } from '../../utils/data';

test.describe('Workspace and projects', { tag: '@regression' }, () => {
  test.use({ signedIn: true });

  test('TC-PRJ-01 creates a project and opens its setup page', { tag: '@smoke' }, async ({ page, workspace, apiSetup, topNav }) => {
    const name = unique('Orders');
    await workspace.goto();
    await workspace.createProject(name, 'Created through the UI');
    await page.waitForURL(/\/projects\/\d+\/setup$/);
    await expect(apiSetup.heading).toHaveText('API Setup');
    await expect(topNav.breadcrumb).toContainText(name);

    await workspace.goto();
    await expect(workspace.row(name)).toContainText('Created through the UI');
    await expect(workspace.row(name)).toContainText('No specification');
    await expect(workspace.row(name)).toContainText('0/0');
  });

  test('TC-PRJ-02 duplicate name is refused, ignoring case', async ({ workspace, project }) => {
    await workspace.goto();
    await workspace.createProject(project.name.toUpperCase());
    await expect(workspace.dialog).toContainText('A project with this name already exists');
    await expect(workspace.dialog).toBeVisible();
  });

  test('TC-PRJ-03 name is required and limited to 100 characters', async ({ workspace }) => {
    await workspace.goto();
    await workspace.openDialog();
    await expect(workspace.nameInput).toBeFocused();
    await workspace.createButton.click();
    await expect(workspace.dialog).toContainText('Project name is required');
    await workspace.nameInput.pressSequentially('x'.repeat(101));
    await expect(workspace.nameInput).toHaveValue('x'.repeat(100));
  });

  test('TC-PRJ-04 dialog closes with Cancel, Escape and the backdrop', async ({ page, workspace }) => {
    await workspace.goto();
    await workspace.openDialog();
    await workspace.cancelButton.click();
    await expect(workspace.dialog).toBeHidden();
    await workspace.openDialog();
    await page.keyboard.press('Escape');
    await expect(workspace.dialog).toBeHidden();
    await workspace.openDialog();
    await page.mouse.click(10, 300);
    await expect(workspace.dialog).toBeHidden();
  });

  test('TC-PRJ-05 row opens with the keyboard', async ({ page, workspace, project }) => {
    await workspace.goto();
    await workspace.row(project.name).focus();
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(new RegExp(`/projects/${project.id}/setup$`));
  });

  test('TC-PRJ-06 project switcher changes the open project', async ({ page, api, apiSetup, topNav, project }) => {
    const other = await api.createProject(unique('Other'));
    await apiSetup.goto(project.id);
    await topNav.switchProject(other.name);
    await expect(page).toHaveURL(new RegExp(`/projects/${other.id}/`));
    await expect(topNav.projectSwitcher).toContainText(other.name);
  });

  test('TC-PRJ-07 rename through PATCH is shown in the workspace', async ({ api, workspace, project }) => {
    const renamed = unique('Renamed');
    expect((await api.patch(`/api/projects/${project.id}`, { name: renamed })).status()).toBe(200);
    await workspace.goto();
    await expect(workspace.row(renamed)).toBeVisible();
    await expect(workspace.row(project.name)).toHaveCount(0);
  });
});
