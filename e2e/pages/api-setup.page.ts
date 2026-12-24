import type { Locator, Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { BasePage } from './base.page';

/** M07 API Setup and M08 operation explorer. */
export class ApiSetupPage extends BasePage {
  readonly fileInput: Locator;
  readonly dropZone: Locator;
  readonly environmentName: Locator;
  readonly baseUrl: Locator;
  readonly authType: Locator;
  readonly saveButton: Locator;
  readonly toast: Locator;
  readonly explorerHeading: Locator;
  readonly noSpecText: Locator;

  constructor(page: Page) {
    super(page);
    this.fileInput = page.locator('input[type="file"]');
    this.dropZone = page.getByRole('button', { name: /Drop a specification file here/ });
    this.environmentName = page.getByLabel('Environment name');
    this.baseUrl = page.getByLabel('Base URL');
    this.authType = page.locator('#f-auth-type');
    this.saveButton = page.getByRole('button', { name: 'Save and explore' });
    this.toast = page.getByText('Settings saved.');
    this.explorerHeading = page.getByRole('heading', { name: 'Operation explorer' });
    this.noSpecText = page.getByText('No valid specification uploaded yet.');
  }

  async goto(projectId: number) {
    await this.page.goto(`/projects/${projectId}/setup`);
  }

  /** Uploads through the file picker input and returns the server response. */
  async upload(file: string) {
    const response = this.page.waitForResponse(
      (r) => r.url().includes('/specifications') && r.request().method() === 'POST',
    );
    await this.fileInput.setInputFiles(file);
    return response;
  }

  /** Drops a file on the drop zone with a real DataTransfer object. */
  async drop(file: string) {
    const transfer = await this.page.evaluateHandle(
      ([text, name]) => {
        const dt = new DataTransfer();
        dt.items.add(new File([text], name));
        return dt;
      },
      [readFileSync(file, 'utf8'), path.basename(file)],
    );
    await this.dropZone.dispatchEvent('drop', { dataTransfer: transfer });
  }

  /** Value printed after a label (Format, Paths, Operations) in the active-spec row. */
  specFact(label: 'Format' | 'Paths' | 'Operations'): Locator {
    return this.page.locator(`xpath=//span[starts-with(normalize-space(text()),'${label}')]/span`);
  }

  async setEnvironment(name: string, url: string) {
    await this.environmentName.fill(name);
    await this.baseUrl.fill(url);
  }

  async setBearerToken(token: string) {
    await this.authType.selectOption('bearer');
    await this.page.getByLabel('Token').fill(token);
  }

  operation(method: string, url: string): Locator {
    return this.page.locator('li > button[aria-expanded]', { hasText: method }).filter({
      has: this.page.getByText(url, { exact: true }),
    });
  }
}
