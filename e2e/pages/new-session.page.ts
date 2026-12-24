import type { Locator, Page } from '@playwright/test';
import { BasePage } from './base.page';

export type Category = 'Positive' | 'Negative' | 'Boundary' | 'Multi-step';

/** M10 New Test Session. */
export class NewSessionPage extends BasePage {
  readonly startButton: Locator;
  readonly authorize: Locator;
  readonly selectedCount: Locator;
  readonly selectAll: Locator;
  readonly clear: Locator;
  readonly sequenceRadio: Locator;
  readonly sequenceSelect: Locator;
  readonly schemaRules: Locator;
  readonly llm: Locator;

  constructor(page: Page) {
    super(page);
    this.startButton = page.getByRole('button', { name: 'Start', exact: true }).last();
    this.authorize = page.getByRole('checkbox', { name: /I confirm that I own this API/ });
    this.selectedCount = page.getByText(/\d+ \/ \d+ selected/);
    this.selectAll = page.getByRole('button', { name: 'Select all' });
    this.clear = page.getByRole('button', { name: 'Clear' });
    this.sequenceRadio = page.getByRole('radio', { name: 'One call sequence' });
    this.sequenceSelect = page.getByRole('combobox', { name: 'Call sequence' });
    this.schemaRules = page.getByRole('checkbox', { name: 'Schema rules' });
    this.llm = page.getByRole('checkbox', { name: /LLM-assisted/ });
  }

  async goto(projectId: number) {
    await this.page.goto(`/projects/${projectId}/sessions/new`);
  }

  category(name: Category): Locator {
    return this.page.getByRole('checkbox', { name, exact: true });
  }

  async chooseCategories(...wanted: Category[]) {
    for (const c of ['Positive', 'Negative', 'Boundary', 'Multi-step'] as Category[]) {
      await this.category(c).setChecked(wanted.includes(c));
    }
  }

  /** Confirms authorization, starts the run and waits for the results page. */
  async startAndWait() {
    await this.authorize.check();
    await this.startButton.click();
    await this.page.waitForURL(/\/sessions\/\d+\/results$/, { timeout: 30_000 });
  }
}
