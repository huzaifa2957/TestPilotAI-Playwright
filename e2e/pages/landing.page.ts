import type { Locator, Page } from '@playwright/test';
import { BasePage } from './base.page';

/** M00 public landing page. */
export class LandingPage extends BasePage {
  readonly signInLink: Locator;
  readonly createAccountLink: Locator;
  readonly getStartedLink: Locator;
  readonly hero: Locator;
  readonly steps: Locator;
  readonly features: Locator;

  constructor(page: Page) {
    super(page);
    this.signInLink = page.getByRole('banner').getByRole('link', { name: 'Sign in' });
    this.createAccountLink = page.getByRole('banner').getByRole('link', { name: 'Create account' });
    this.getStartedLink = page.getByRole('link', { name: 'Get started' }).first();
    this.hero = page.locator('figure > div'); // CSS child selector
    this.steps = page.locator('#how ol > li'); // CSS id + child selector
    this.features = page.locator("xpath=//section[@id='features']//article"); // XPath
  }

  async goto() {
    await this.page.goto('/');
  }

  async jumpTo(section: 'How it works' | 'Features' | 'Roadmap') {
    await this.page.getByRole('navigation', { name: 'Sections' }).getByRole('link', { name: section }).click();
  }
}
