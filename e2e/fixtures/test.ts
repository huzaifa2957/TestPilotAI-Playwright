import { test as base, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { ApiSetupPage } from '../pages/api-setup.page';
import { TopNav } from '../pages/components/top-nav.component';
import { CoveragePage } from '../pages/coverage.page';
import { DependencyMapPage } from '../pages/dependency-map.page';
import { LandingPage } from '../pages/landing.page';
import { NewSessionPage } from '../pages/new-session.page';
import { RegisterPage } from '../pages/register.page';
import { ResultsPage } from '../pages/results.page';
import { SignInPage } from '../pages/sign-in.page';
import { WorkspacePage } from '../pages/workspace.page';
import { TestPilotApi, body } from '../utils/api-client';
import type { Project } from '../utils/api-client';
import { newCredentials, unique } from '../utils/data';
import type { Credentials } from '../utils/data';
import { AUTH_FILE, BOOKSTORE_SPEC, TOKEN_KEY } from '../utils/env';

export interface SavedSession {
  email: string;
  token: string;
}

interface Options {
  /** Option fixture: open pages with the session saved by auth.setup.ts. */
  signedIn: boolean;
}

interface Pages {
  landing: LandingPage;
  signInPage: SignInPage;
  registerPage: RegisterPage;
  workspace: WorkspacePage;
  apiSetup: ApiSetupPage;
  dependencyMap: DependencyMapPage;
  newSession: NewSessionPage;
  results: ResultsPage;
  coverage: CoveragePage;
  topNav: TopNav;
}

interface Data {
  /** API client that uses the saved session. */
  api: TestPilotApi;
  /** A brand-new registered account, for tests that must not share state. */
  freshUser: Credentials;
  /** An empty project of the signed-in user. */
  project: Project;
  /** A project with the bookstore specification, environment and token already configured. */
  readyProject: Project;
  /** Automatic: attaches the browser console and any 5xx response to a failing test. */
  diagnostics: void;
}

export const test = base.extend<Options & Pages & Data, { session: SavedSession }>({
  signedIn: [false, { option: true }],

  // Worker fixture: the file is read once per worker, not once per test.
  session: [
    async ({}, use) => {
      await use(JSON.parse(readFileSync(AUTH_FILE, 'utf8')) as SavedSession);
    },
    { scope: 'worker' },
  ],

  // Overrides the built-in page. The app keeps its token in sessionStorage, which
  // storageState() does not save, so the token is written before the app starts.
  page: async ({ page, signedIn, session }, use) => {
    if (signedIn) {
      await page.addInitScript(
        ([key, token]) => {
          if (sessionStorage.getItem('e2e.seeded')) return; // respect a later sign-out
          sessionStorage.setItem('e2e.seeded', '1');
          sessionStorage.setItem(key, token);
        },
        [TOKEN_KEY, session.token],
      );
    }
    await use(page);
  },

  landing: async ({ page }, use) => use(new LandingPage(page)),
  signInPage: async ({ page }, use) => use(new SignInPage(page)),
  registerPage: async ({ page }, use) => use(new RegisterPage(page)),
  workspace: async ({ page }, use) => use(new WorkspacePage(page)),
  apiSetup: async ({ page }, use) => use(new ApiSetupPage(page)),
  dependencyMap: async ({ page }, use) => use(new DependencyMapPage(page)),
  newSession: async ({ page }, use) => use(new NewSessionPage(page)),
  results: async ({ page }, use) => use(new ResultsPage(page)),
  coverage: async ({ page }, use) => use(new CoveragePage(page)),
  topNav: async ({ page }, use) => use(new TopNav(page)),

  api: async ({ request, session }, use) => use(new TestPilotApi(request, session.token)),

  freshUser: async ({ request }, use) => {
    const user = newCredentials();
    await body(await new TestPilotApi(request).register(user), 201);
    await use(user);
  },

  project: async ({ api }, use) => use(await api.createProject(unique('Project'), 'Created by a fixture')),

  readyProject: async ({ api }, use) => {
    const project = await api.createProject(unique('Bookstore'), 'Ready to test');
    await body(await api.uploadSpec(project.id, BOOKSTORE_SPEC), 201);
    await api.configureBookstore(project.id);
    await use(project);
  },

  diagnostics: [
    async ({ page }, use, testInfo) => {
      const lines: string[] = [];
      page.on('console', (m) => lines.push(`[${m.type()}] ${m.text()}`));
      page.on('response', (r) => r.status() >= 500 && lines.push(`[http ${r.status()}] ${r.url()}`));
      await use();
      if (testInfo.status !== testInfo.expectedStatus && lines.length) {
        await testInfo.attach('browser-log', { body: lines.join('\n'), contentType: 'text/plain' });
      }
    },
    { auto: true },
  ],
});

export { expect };
