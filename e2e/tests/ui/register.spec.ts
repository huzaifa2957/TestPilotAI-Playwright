import { test, expect } from '../../fixtures/test';
import { loadJson, newCredentials } from '../../utils/data';

interface Row {
  id: string;
  title: string;
  fullName: string;
  email: string;
  password: string;
  confirm: string;
  errors: string[];
}

test.describe('Registration', { tag: '@regression' }, () => {
  test.beforeEach(async ({ registerPage }) => {
    await registerPage.goto();
  });

  test('TC-REG-01 valid data creates the account', { tag: '@smoke' }, async ({ page, registerPage, signInPage }) => {
    const user = newCredentials();
    await registerPage.register(user);
    await expect(page).toHaveURL(/\/signin$/);
    await expect(signInPage.successBanner).toHaveText('Account created. You can sign in now.');
    await signInPage.signIn(user.email, user.password);
    await expect(page).toHaveURL(/\/workspace$/);
  });

  // Data-driven: one test per row of test-data/registration.json.
  for (const row of loadJson<Row[]>('registration.json')) {
    test(`${row.id} rejects ${row.title}`, { tag: '@data' }, async ({ page, registerPage }) => {
      await registerPage.register(row);
      for (const message of row.errors) await expect(page.getByText(message, { exact: true })).toBeVisible();
      await expect(page).toHaveURL(/\/register$/);
    });
  }

  test('TC-REG-10 registered email is refused', async ({ registerPage, freshUser }) => {
    await registerPage.register({ ...freshUser, email: freshUser.email.toUpperCase() });
    await expect(registerPage.messages).toHaveText('Email already registered');
  });

  test('TC-REG-11 full name over 120 characters explains the limit', { tag: '@defect' }, async ({ registerPage }) => {
    test.fail(true, 'DEF-03: the page answers "Full name is required" although a name was typed');
    await registerPage.register({ ...newCredentials(), fullName: 'a'.repeat(121) });
    await expect(registerPage.fieldErrors('f-full-name')).toHaveText(/120|too long/i);
  });
});
