import { test, expect } from '../../fixtures/test';

test.describe('Dependency map, test session, results and coverage', { tag: '@regression' }, () => {
  test.use({ signedIn: true });

  test('TC-MAP-01 draws every operation and toggles edges', { tag: ['@smoke', '@mobile'] }, async ({ dependencyMap, readyProject }) => {
    await dependencyMap.goto(readyProject.id);
    await expect(dependencyMap.nodes).toHaveCount(7);
    await expect(dependencyMap.counts).toContainText('4 used');
    await expect(dependencyMap.counts).toContainText('4 auth');
    await expect(dependencyMap.edges).toHaveCount(4);
    await dependencyMap.showAuth.check();
    await expect(dependencyMap.edges).toHaveCount(8);
    await expect(dependencyMap.confidence).toBeDisabled();
    await dependencyMap.showAlternatives.check();
    await expect(dependencyMap.confidence).toBeEnabled();
    await expect(dependencyMap.edges).not.toHaveCount(8);
  });

  test('TC-MAP-02 shows the binding between two operations', async ({ dependencyMap, readyProject }) => {
    await dependencyMap.goto(readyProject.id);
    await dependencyMap.node('GET /orders/{orderId}').click();
    await expect(dependencyMap.operationPanel).toContainText('Incoming bindings');
    await dependencyMap.operationPanel.getByRole('button', { name: /POST \/orders\.id/ }).first().click();
    await expect(dependencyMap.bindingField('Producer')).toHaveText('POST /orders');
    await expect(dependencyMap.bindingField('Consumer field')).toHaveText('path.orderId');
    await expect(dependencyMap.bindingField('Confidence')).toHaveText('0.90');
  });

  test('TC-MAP-03 every call sequence starts with the sign-in call', async ({ dependencyMap, readyProject }) => {
    await dependencyMap.goto(readyProject.id);
    await expect(dependencyMap.sequences).toHaveCount(7);
    for (const sequence of await dependencyMap.sequences.all()) {
      await expect(sequence.locator('ol > li').first()).toContainText('POST /auth/login');
    }
  });

  test('TC-SES-01 cannot start without authorization, scope or category', async ({ newSession, readyProject }) => {
    await newSession.goto(readyProject.id);
    await expect(newSession.selectedCount).toHaveText('7 / 7 selected');
    await expect(newSession.startButton).toBeDisabled();
    await newSession.authorize.check();
    await expect(newSession.startButton).toBeEnabled();
    await newSession.clear.click();
    await expect(newSession.selectedCount).toHaveText('0 / 7 selected');
    await expect(newSession.startButton).toBeDisabled();
    await newSession.selectAll.click();
    await newSession.chooseCategories();
    await expect(newSession.page.getByText('Select at least one category.')).toBeVisible();
    await expect(newSession.startButton).toBeDisabled();
  });

  test('TC-SES-02 one call sequence shows its steps in order', async ({ page, newSession, readyProject }) => {
    await newSession.goto(readyProject.id);
    await newSession.sequenceRadio.check();
    await newSession.sequenceSelect.selectOption({ label: 'CRUD workflow: order (5 steps)' });
    await expect(page.locator('ol > li')).toHaveText([
      '1. POST /auth/login',
      '2. POST /books',
      '3. POST /orders',
      '4. GET /orders/{orderId}',
      '5. DELETE /orders/{orderId}',
    ]);
  });

  test('TC-SES-03 project without a specification links back to setup', async ({ page, newSession, project }) => {
    await newSession.goto(project.id);
    await expect(page.getByText('This project has no valid specification yet.')).toBeVisible();
    await page.getByRole('link', { name: 'Upload a specification in API Setup' }).click();
    await expect(page).toHaveURL(new RegExp(`/projects/${project.id}/setup$`));
  });

  test('TC-RES-01 full run: start, results, evidence, coverage', { tag: '@smoke' }, async ({ page, newSession, results, coverage, readyProject }) => {
    await test.step('run a session with all categories', async () => {
      await newSession.goto(readyProject.id);
      await newSession.startAndWait();
    });

    await test.step('summary numbers add up', async () => {
      await expect(results.heading).toHaveText('Functional Results');
      await expect(page.getByText('Completed', { exact: true })).toBeVisible();
      const total = await results.cardNumber('Total');
      const parts = [await results.cardNumber('Passed'), await results.cardNumber('Failed'), await results.cardNumber('No response')];
      expect(total).toBeGreaterThan(0);
      expect(parts.reduce((a, b) => a + b)).toBe(total);
      await expect(results.rows).toHaveCount(total);
    });

    await test.step('the FAIL filter shows only failures', async () => {
      const failed = await results.cardNumber('Failed');
      await results.filterByVerdict('FAIL');
      await expect(results.rows).toHaveCount(failed);
      await expect(results.rows.filter({ hasText: 'PASS' })).toHaveCount(0);
    });

    await test.step('a planted bug is found and its evidence is masked', async () => {
      const bug = results.rows.filter({ hasText: 'POST /orders [positive]' });
      await expect(bug).toContainText('unexpected_status');
      await bug.click();
      await expect(results.drawer).toContainText('Request (masked)');
      await expect(results.drawer).toContainText('****');
      await page.keyboard.press('Escape');
      await expect(results.drawer).toBeHidden();
    });

    await test.step('coverage counts every operation', async () => {
      await results.coverageButton.click();
      await page.waitForURL(/\/coverage\?session=\d+$/);
      await expect(coverage.ratio('Operation')).toHaveText('7 / 7');
      await expect(coverage.ratio('Path')).toHaveText('5 / 5');
      await expect(coverage.ratio('Status-code pairs')).toHaveText(/^[1-9]\d* \/ 23$/);
      await expect(coverage.operationRows).toHaveCount(7);
    });
  });

  test('TC-RES-02 log and resource pool tabs load on demand', async ({ page, newSession, results, readyProject }) => {
    await newSession.goto(readyProject.id);
    await newSession.chooseCategories('Multi-step');
    await newSession.startAndWait();
    const log = page.waitForResponse((r) => r.url().endsWith('/log'));
    await results.tab('Log').click();
    expect((await log).status()).toBe(200);
    await expect(page.locator('ol > li').first()).toBeVisible();
    await results.tab('Resource pool').click();
    await expect(page.getByRole('columnheader', { name: 'Producer' })).toBeVisible();
    await expect(page.getByRole('cell', { name: 'book.id', exact: true })).toBeVisible();
    // The token in the pool is a secret, so it is masked (FR5.4).
    await expect(page.locator('tr', { hasText: 'access_token' })).toContainText('masked');
  });

  test('TC-COV-01 coverage before any session is zero', async ({ coverage, readyProject }) => {
    await coverage.goto(readyProject.id);
    await expect(coverage.noSessionNotice).toBeVisible();
    await expect(coverage.ratio('Operation')).toHaveText('0 / 7');
  });

  test('TC-COV-02 sign-in returns to the coverage of the same session', { tag: '@defect' }, async ({ browser, api, freshUser }) => {
    test.fail(true, 'DEF-04: the ?session= part of the address is lost during sign-in');
    await api.login(freshUser);
    const own = await api.createProject('Shared link');
    const context = await browser.newContext(); // signed out
    const page = await context.newPage();
    await page.goto(`/projects/${own.id}/coverage?session=1`);
    await page.locator('#f-email').fill(freshUser.email);
    await page.locator('#f-password').fill(freshUser.password);
    await page.keyboard.press('Enter');
    await page.waitForURL(`**/projects/${own.id}/coverage**`);
    expect(new URL(page.url()).search).toBe('?session=1');
    await context.close();
  });
});
