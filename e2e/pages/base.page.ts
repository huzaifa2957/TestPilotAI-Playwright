import type { Locator, Page } from '@playwright/test';

/** Behaviour shared by every page object. */
export abstract class BasePage {
  readonly heading: Locator;
  readonly errorAlert: Locator;
  readonly spinner: Locator;

  constructor(readonly page: Page) {
    this.heading = page.getByRole('heading', { level: 1 });
    this.errorAlert = page.getByRole('alert');
    this.spinner = page.getByRole('status').filter({ hasText: /^Loading$/ });
  }

  /** Validation message shown directly under a labelled field (XPath sibling lookup). */
  fieldErrors(fieldId: string): Locator {
    return this.page.locator(`xpath=//input[@id='${fieldId}']/following-sibling::p`);
  }
}
