import path from 'node:path';
import { test, expect } from '../../fixtures/test';
import { bookstoreToken } from '../../utils/api-client';
import { loadCsv, loadJson } from '../../utils/data';
import { BOOKSTORE_SPEC, BOOKSTORE_URL, SPECS_DIR } from '../../utils/env';

const spec = (file: string) => path.join(SPECS_DIR, file);

test.describe('API Setup', { tag: '@regression' }, () => {
  test.use({ signedIn: true });
  test.beforeEach(async ({ apiSetup, project }) => {
    await apiSetup.goto(project.id);
    await expect(apiSetup.saveButton).toBeEnabled(); // the form is ready once the project has loaded
    await expect(apiSetup.noSpecText).toBeVisible();
  });

  test('TC-SPEC-01 uploads an OpenAPI 3 file', { tag: '@smoke' }, async ({ page, apiSetup }) => {
    expect((await apiSetup.upload(BOOKSTORE_SPEC)).status()).toBe(201);
    await expect(page.getByText('Uploaded and valid')).toBeVisible();
    await expect(apiSetup.specFact('Format')).toHaveText('openapi3');
    await expect(apiSetup.specFact('Paths')).toHaveText('5');
    await expect(apiSetup.specFact('Operations')).toHaveText('7');
  });

  // Data-driven: one test per row of test-data/invalid-specs.csv.
  for (const row of loadCsv('invalid-specs.csv')) {
    test(`${row.id} rejects ${row.file}`, { tag: '@data' }, async ({ apiSetup }) => {
      expect((await apiSetup.upload(spec(row.file))).status()).toBe(422);
      await expect(apiSetup.errorAlert).toContainText(row.error);
      await expect(apiSetup.errorAlert).toContainText(row.file);
    });
  }

  test('TC-SPEC-06 unsupported extension is refused in the browser', async ({ apiSetup }) => {
    await apiSetup.drop(spec('notes.txt'));
    await expect(apiSetup.errorAlert).toHaveText('Unsupported file type. Use .yaml, .yml, .json.');
  });

  test('TC-SPEC-07 drag and drop uploads a Swagger 2 file', async ({ apiSetup }) => {
    await apiSetup.drop(spec('petstore_v2.json'));
    await expect(apiSetup.specFact('Format')).toHaveText('swagger2');
    await expect(apiSetup.specFact('Operations')).toHaveText('20');
  });

  test('TC-SPEC-08 an invalid file never replaces the valid one', async ({ page, apiSetup }) => {
    await apiSetup.upload(BOOKSTORE_SPEC);
    expect((await apiSetup.upload(spec('not_openapi.json'))).status()).toBe(422);
    await expect(apiSetup.errorAlert).toBeVisible();
    await page.reload();
    await expect(page.getByText('Active spec')).toBeVisible();
    await expect(page.getByText('bookstore.yaml')).toBeVisible();
    await expect(apiSetup.specFact('Operations')).toHaveText('7');
  });

  test('TC-ENV-01 saves the environment and lists the operations', { tag: '@smoke' }, async ({ page, apiSetup }) => {
    await apiSetup.upload(BOOKSTORE_SPEC);
    await apiSetup.setEnvironment('local', `${BOOKSTORE_URL}/`);
    await apiSetup.saveButton.click();
    await expect(apiSetup.toast).toBeVisible();
    await expect(apiSetup.explorerHeading).toBeVisible();
    await expect(page.locator('li > button[aria-expanded]')).toHaveCount(7);
    await expect(apiSetup.toast).toBeHidden(); // disappears by itself after 3.5 s

    const row = apiSetup.operation('GET', '/books');
    await expect(row).toHaveAttribute('aria-expanded', 'false');
    await row.click();
    await expect(row).toHaveAttribute('aria-expanded', 'true');
    await expect(page.getByRole('cell', { name: 'limit' })).toBeVisible();
  });

  // Data-driven: one test per row of test-data/base-urls.json.
  for (const row of loadJson<{ id: string; title: string; url: string; error: string }[]>('base-urls.json')) {
    test(`${row.id} rejects a base URL: ${row.title}`, { tag: '@data' }, async ({ apiSetup }) => {
      await apiSetup.upload(BOOKSTORE_SPEC);
      await apiSetup.setEnvironment('local', row.url);
      await apiSetup.saveButton.click();
      await expect(apiSetup.fieldErrors('f-base-url')).toHaveText(row.error);
      await expect(apiSetup.explorerHeading).toBeHidden();
    });
  }

  test('TC-ENV-06 saved token is only ever shown masked', async ({ page, apiSetup, request }) => {
    const token = await bookstoreToken(request);
    await apiSetup.upload(BOOKSTORE_SPEC);
    await apiSetup.setEnvironment('local', BOOKSTORE_URL);
    await apiSetup.setBearerToken(token);
    await apiSetup.saveButton.click();
    await expect(page.getByText(`****${token.slice(-4)}`)).toBeVisible();
    await expect(page.getByLabel('Token')).toHaveValue('');
    expect(await page.content()).not.toContain(token);
  });

  test('TC-ENV-07 input typed while the page is loading is kept', { tag: '@defect' }, async ({ page, apiSetup, project }) => {
    test.fail(true, 'DEF-05: the form is reset when the project data arrives');
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    await page.route(`**/api/projects/${project.id}/auth`, async (route) => {
      await gate;
      await route.continue();
    });
    await page.reload();
    await apiSetup.environmentName.fill('typed early');
    release();
    await expect(apiSetup.saveButton).toBeEnabled(); // the data has arrived
    await expect(apiSetup.environmentName).toHaveValue('typed early', { timeout: 2_000 });
  });
});
