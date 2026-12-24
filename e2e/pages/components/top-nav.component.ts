import type { Locator, Page } from '@playwright/test';

type Tab = 'API Setup' | 'Dependency Map' | 'New Session' | 'Results' | 'Coverage';

/** Top bar, project tabs and breadcrumb of the signed-in application. */
export class TopNav {
  readonly accountButton: Locator;
  readonly projectSwitcher: Locator;
  readonly breadcrumb: Locator;
  readonly menu: Locator;
  private readonly tabs: Locator;

  constructor(readonly page: Page) {
    this.accountButton = page.locator('header button[aria-haspopup="menu"]').last();
    this.projectSwitcher = page.getByRole('button', { name: /^Project/ });
    this.breadcrumb = page.getByRole('navigation', { name: 'Breadcrumb' });
    this.menu = page.getByRole('menu');
    this.tabs = page.getByRole('navigation', { name: 'Project' });
  }

  tab(name: Tab): Locator {
    return this.tabs.getByText(name, { exact: true });
  }

  async open(name: Tab) {
    await this.tab(name).click();
  }

  async signOut() {
    await this.accountButton.click();
    await this.page.getByRole('menuitem', { name: 'Sign out' }).click();
  }

  async switchProject(name: string) {
    await this.projectSwitcher.click();
    await this.page.getByRole('menuitem', { name }).click();
  }
}
