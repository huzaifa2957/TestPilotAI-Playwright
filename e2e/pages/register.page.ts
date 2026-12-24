import type { Locator, Page } from '@playwright/test';
import { BasePage } from './base.page';

/** M02 Create account. */
export class RegisterPage extends BasePage {
  readonly fullName: Locator;
  readonly email: Locator;
  readonly password: Locator;
  readonly confirm: Locator;
  readonly submit: Locator;
  readonly messages: Locator;

  constructor(page: Page) {
    super(page);
    this.fullName = page.getByLabel('Full name');
    this.email = page.getByLabel('Email');
    this.password = page.getByLabel('Password', { exact: true });
    this.confirm = page.getByLabel('Confirm password');
    this.submit = page.getByRole('button', { name: 'Create account' });
    this.messages = page.locator('form input + p'); // CSS adjacent sibling: first error of each field
  }

  async goto() {
    await this.page.goto('/register');
  }

  async register(data: { fullName: string; email: string; password: string; confirm?: string }) {
    await this.fullName.fill(data.fullName);
    await this.email.fill(data.email);
    await this.password.fill(data.password);
    await this.confirm.fill(data.confirm ?? data.password);
    await this.submit.click();
  }
}
