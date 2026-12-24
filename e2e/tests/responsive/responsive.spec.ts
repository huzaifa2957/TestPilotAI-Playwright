import { test, expect } from '../../fixtures/test';

/** `supported` follows SRS UI-5: designed for 1280 px, usable down to 1024 px, mobile not targeted. */
const viewports = [
  { name: 'desktop', width: 1440, height: 900, supported: true },
  { name: 'laptop', width: 1280, height: 720, supported: true },
  { name: 'small laptop', width: 1024, height: 768, supported: true },
  { name: 'tablet', width: 768, height: 1024, supported: false },
  { name: 'phone', width: 390, height: 844, supported: false },
];

/** Pixels by which the page is wider than the window (0 = no sideways scrolling). */
const overflow = () => document.documentElement.scrollWidth - document.documentElement.clientWidth;

test.describe('Responsive design', { tag: ['@responsive', '@regression'] }, () => {
  for (const [i, v] of viewports.entries()) {
    test.describe(`${v.name} ${v.width}x${v.height}`, () => {
      test.use({ viewport: { width: v.width, height: v.height } });

      test(`TC-RSP-${i + 1}A landing page fits the ${v.name} width`, async ({ page, landing }, testInfo) => {
        test.fail(!v.supported, 'Documented limit (SRS UI-5): widths below 1024 px are not targeted');
        await landing.goto();
        await expect(landing.heading).toBeVisible();
        await testInfo.attach(`landing-${v.name}`, { body: await page.screenshot(), contentType: 'image/png' });
        expect(await page.evaluate(overflow)).toBe(0);
      });

      test(`TC-RSP-${i + 1}B sign-in form is usable on a ${v.name}`, async ({ page, signInPage }, testInfo) => {
        await signInPage.goto();
        await signInPage.submit.scrollIntoViewIfNeeded();
        await expect(signInPage.submit).toBeInViewport();
        await testInfo.attach(`signin-${v.name}`, { body: await page.screenshot(), contentType: 'image/png' });
        const width = (await signInPage.email.boundingBox())!.width;
        expect(width, 'email field width').toBeGreaterThan(200);
      });
    });
  }
});
