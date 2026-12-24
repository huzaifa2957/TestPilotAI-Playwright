import type { Locator, Page } from '@playwright/test';
import { BasePage } from './base.page';

/** M09 Dependency Map (React Flow canvas). */
export class DependencyMapPage extends BasePage {
  readonly nodes: Locator;
  readonly edges: Locator;
  readonly showAuth: Locator;
  readonly showAlternatives: Locator;
  readonly confidence: Locator;
  readonly counts: Locator;
  readonly newSessionButton: Locator;
  readonly operationPanel: Locator;
  readonly sequences: Locator;

  constructor(page: Page) {
    super(page);
    this.nodes = page.locator('.react-flow__node-operation'); // CSS class
    this.edges = page.locator('.react-flow__edge');
    this.showAuth = page.getByRole('checkbox', { name: 'Show auth edges' });
    this.showAlternatives = page.getByRole('checkbox', { name: 'Show alternatives' });
    this.confidence = page.getByRole('slider', { name: 'Minimum confidence of alternative edges' });
    this.counts = page.getByText(/\d+ used · \d+ alternatives · \d+ auth/);
    this.operationPanel = page.getByRole('complementary', { name: 'Operation bindings' });
    this.sequences = page.locator('li[title="Highlight this sequence on the map"]');
    this.newSessionButton = page.getByRole('button', { name: 'New test session' });
  }

  node(operation: string): Locator {
    return this.page.locator(`.react-flow__node[data-id="${operation}"]`);
  }

  /** Value of one field in the "Binding" panel (XPath: definition after its term). */
  bindingField(term: string): Locator {
    return this.page.locator(`xpath=//aside//dt[normalize-space()='${term}']/following-sibling::dd`);
  }

  async goto(projectId: number) {
    await this.page.goto(`/projects/${projectId}/dependencies`);
  }
}
