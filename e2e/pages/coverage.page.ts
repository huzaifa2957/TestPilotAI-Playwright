import type { Locator, Page } from '@playwright/test';
import { BasePage } from './base.page';

type Metric = 'Operation' | 'Path' | 'Parameter' | 'Value partition' | 'Status-code pairs';

/** M17 Coverage. */
export class CoveragePage extends BasePage {
  readonly operationRows: Locator;
  readonly noSessionNotice: Locator;

  constructor(page: Page) {
    super(page);
    this.operationRows = page.locator('section', { hasText: 'Per-operation coverage' }).locator('tbody tr');
    this.noSessionNotice = page.getByText('No completed session yet: every metric is 0.');
  }

  async goto(projectId: number, sessionId?: number) {
    await this.page.goto(`/projects/${projectId}/coverage${sessionId ? `?session=${sessionId}` : ''}`);
  }

  /** "covered / total" text of one metric card. */
  ratio(metric: Metric): Locator {
    return this.page.locator(`xpath=//p[normalize-space()='${metric}']/following-sibling::p[2]`);
  }
}
