import type { Locator, Page } from '@playwright/test';
import { BasePage } from './base.page';

type Card = 'Total' | 'Passed' | 'Failed' | 'No response' | 'Duration';

/** M12 Functional Results with the evidence drawer. */
export class ResultsPage extends BasePage {
  readonly verdictFilter: Locator;
  readonly categoryFilter: Locator;
  readonly rows: Locator;
  readonly drawer: Locator;
  readonly coverageButton: Locator;

  constructor(page: Page) {
    super(page);
    this.verdictFilter = page.getByRole('combobox', { name: 'Verdict' });
    this.categoryFilter = page.getByRole('combobox', { name: 'Category' });
    this.rows = page.locator('tbody > tr.align-top'); // CSS: test rows, not step rows
    this.drawer = page.getByRole('dialog');
    this.coverageButton = page.getByRole('button', { name: 'View coverage' });
  }

  async goto(sessionId: number) {
    await this.page.goto(`/sessions/${sessionId}/results`);
  }

  /** Number shown on a summary card (XPath: the paragraph after the label). */
  card(label: Card): Locator {
    return this.page.locator(`xpath=//main//p[normalize-space()='${label}']/following-sibling::p[1]`);
  }

  async cardNumber(label: Card): Promise<number> {
    return Number(await this.card(label).innerText());
  }

  async filterByVerdict(verdict: 'PASS' | 'FAIL' | '') {
    const response = this.page.waitForResponse((r) => /\/results(\?|$)/.test(r.url()) && r.ok());
    await this.verdictFilter.selectOption(verdict);
    await response;
  }

  tab(name: 'Results' | 'Log' | 'Resource pool'): Locator {
    return this.page.getByRole('tab', { name });
  }
}
