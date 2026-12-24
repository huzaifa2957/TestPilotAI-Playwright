import type { Locator, Page } from '@playwright/test';
import { BasePage } from './base.page';

/** M05 Workspace with its "New project" dialog. */
export class WorkspacePage extends BasePage {
  readonly newProjectButton: Locator;
  readonly rows: Locator;
  readonly emptyState: Locator;
  readonly dialog: Locator;
  readonly nameInput: Locator;
  readonly descriptionInput: Locator;
  readonly createButton: Locator;
  readonly cancelButton: Locator;

  constructor(page: Page) {
    super(page);
    this.newProjectButton = page.getByRole('button', { name: '+ New project' });
    this.rows = page.locator('table tbody tr[tabindex="0"]'); // CSS: project rows only
    this.emptyState = page.getByText('No projects yet.');
    this.dialog = page.getByRole('dialog', { name: 'New project' });
    this.nameInput = this.dialog.locator('#f-name');
    this.descriptionInput = this.dialog.locator('#f-description');
    this.createButton = this.dialog.getByRole('button', { name: 'Create project' });
    this.cancelButton = this.dialog.getByRole('button', { name: 'Cancel' });
  }

  async goto() {
    await this.page.goto('/workspace');
  }

  /** The row whose first cell is exactly `name` (XPath). */
  row(name: string): Locator {
    return this.page.locator(`xpath=//tbody/tr[td[1][normalize-space()='${name}']]`);
  }

  async openDialog() {
    await this.newProjectButton.click();
    await this.dialog.waitFor();
  }

  async createProject(name: string, description = '') {
    await this.openDialog();
    await this.nameInput.fill(name);
    if (description) await this.descriptionInput.fill(description);
    await this.createButton.click();
  }

  async openProject(name: string) {
    await this.row(name).click();
  }
}
