import { defineConfig, devices } from '@playwright/test';
import { WEB_URL } from './utils/env';
import { servers } from './utils/servers';

/** E2E_EVIDENCE=1 records a screenshot and a video for every test, not only for failures. */
const evidence = !!process.env.E2E_EVIDENCE;
const desktop = { viewport: { width: 1440, height: 900 } };
const uiTests = { testDir: './tests/ui', dependencies: ['setup'] };

export default defineConfig({
  testDir: './tests',
  outputDir: './test-results',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  /** E2E_REPEAT=2 runs every test twice to expose flaky or non-repeatable tests. */
  repeatEach: Number(process.env.E2E_REPEAT ?? 1),
  retries: process.env.CI ? 1 : 0,
  workers: 2,
  timeout: 45_000,
  expect: {
    timeout: 10_000,
    toHaveScreenshot: { maxDiffPixels: 200, animations: 'disabled', caret: 'hide' },
  },
  // GitHub's runners draw fonts slightly differently, so CI has its own reviewed baselines.
  snapshotPathTemplate: `{testDir}/__screenshots__/${process.env.CI ? 'github-actions' : '{platform}'}/{arg}{ext}`,
  reporter: [
    ['list'],
    ['html', { open: 'never', outputFolder: 'playwright-report' }],
    ['junit', { outputFile: 'results/junit.xml' }],
    ['json', { outputFile: 'results/results.json' }],
    ...(process.env.CI ? ([['github']] as const) : []),
  ] as never,
  use: {
    baseURL: WEB_URL,
    actionTimeout: 10_000,
    navigationTimeout: 20_000,
    screenshot: evidence ? 'on' : 'only-on-failure',
    video: evidence ? 'on' : 'retain-on-failure',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'setup', testDir: './tests/setup', testMatch: '*.setup.ts' },

    // Cross-browser: the same UI tests on all three engines.
    { name: 'chromium', ...uiTests, use: { ...devices['Desktop Chrome'], ...desktop } },
    { name: 'firefox', ...uiTests, use: { ...devices['Desktop Firefox'], ...desktop } },
    { name: 'webkit', ...uiTests, use: { ...devices['Desktop Safari'], ...desktop } },

    // Mobile emulation: a few view-only checks, because the SRS (UI-5) does not target mobile devices.
    { name: 'mobile-chrome', ...uiTests, grep: /@mobile/, use: { ...devices['Pixel 7'] } },
    { name: 'mobile-safari', ...uiTests, grep: /@mobile/, use: { ...devices['iPhone 14'] } },

    { name: 'responsive', testDir: './tests/responsive', dependencies: ['setup'], use: { ...devices['Desktop Chrome'] } },
    // Baselines are kept per operating system, for Chromium only.
    { name: 'visual', testDir: './tests/visual', dependencies: ['setup'], use: { ...devices['Desktop Chrome'], ...desktop } },
    { name: 'api', testDir: './tests/api', use: {} },
    ...(process.env.E2E_SERVE ? [{ name: 'serve', testDir: './tests/serve', testMatch: 'keep-alive.ts' }] : []),
    { name: 'ai', testDir: './tests/ai', dependencies: ['setup'], use: { ...devices['Desktop Chrome'], ...desktop } },
  ],
  webServer: servers,
});
