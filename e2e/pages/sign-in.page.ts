import type { Locator, Page } from '@playwright/test';
import { BasePage } from './base.page';

/** M01 Sign in. */
export class SignInPage extends BasePage {
  readonly email: Locator;
  readonly password: Locator;
  readonly submit: Locator;
  readonly successBanner: Locator;
  readonly createAccountLink: Locator;

  constructor(page: Page) {
    super(page);
    this.email = page.locator('#f-email'); // CSS id
    this.password = page.locator("xpath=//input[@type='password']"); // XPath attribute
    this.submit = page.locator('form button[type="submit"]'); // CSS attribute
    this.successBanner = page.getByRole('status');
    this.createAccountLink = page.getByRole('link', { name: 'Create account' });
  }

  async goto() {
    await this.page.goto('/signin');
  }

  async signIn(email: string, password: string) {
    await this.email.fill(email);
    await this.password.fill(password);
    await this.submit.click();
  }

  /** Signs in and waits for the login response, so the caller can check its status. */
  async signInAndWait(email: string, password: string) {
    const response = this.page.waitForResponse(
      (r) => r.url().endsWith('/api/auth/login') && r.request().method() === 'POST',
    );
    await this.signIn(email, password);
    return response;
  }
}
