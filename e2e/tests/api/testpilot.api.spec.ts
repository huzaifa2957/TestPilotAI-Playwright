import { test, expect } from '@playwright/test';
import type { APIRequestContext } from '@playwright/test';
import { TestPilotApi, body } from '../../utils/api-client';
import { newCredentials, unique } from '../../utils/data';
import { API_URL, BOOKSTORE_SPEC, BOOKSTORE_URL } from '../../utils/env';

test.describe('TestPilot REST API', { tag: ['@api', '@regression'] }, () => {
  // One worker, so beforeAll and its user are created once for the whole group.
  test.describe.configure({ mode: 'default' });

  let request: APIRequestContext;
  let api: TestPilotApi;
  const user = newCredentials();

  test.beforeAll(async ({ playwright }) => {
    request = await playwright.request.newContext();
    api = new TestPilotApi(request);
    await body(await api.register(user), 201);
    await api.login(user);
  });
  test.afterAll(async () => {
    await request.dispose();
  });

  test('TC-API-01 GET /health', { tag: '@smoke' }, async () => {
    expect(await body(await api.get('/health'), 200)).toEqual({ status: 'ok', version: expect.any(String) });
  });

  test('TC-API-02 GET /api/auth/me never returns the password', async () => {
    const me = await body(await api.get('/api/auth/me'), 200);
    expect(me).toEqual({ id: expect.any(Number), full_name: user.fullName, email: user.email });
  });

  test('TC-API-03 POST and GET a project', async () => {
    const name = unique('API');
    const created = await api.createProject(`  ${name}  `, 'From the API');
    expect(created).toMatchObject({ name, description: 'From the API', status: 'no_spec' });
    expect(await body(await api.get(`/api/projects/${created.id}`), 200)).toEqual(created);
  });

  test('TC-API-04 PUT replaces the environment', async () => {
    const { id } = await api.createProject(unique('API'));
    const put = await api.put(`/api/projects/${id}/environment`, { environment_name: 'qa', base_url: `${BOOKSTORE_URL}//` });
    expect(await body(put, 200)).toMatchObject({ environment_name: 'qa', base_url: BOOKSTORE_URL });
  });

  test('TC-API-05 PATCH renames a project and keeps names unique', async () => {
    const first = await api.createProject(unique('API'), 'kept');
    const second = await api.createProject(unique('API'));
    const name = unique('Patched');
    expect(await body(await api.patch(`/api/projects/${first.id}`, { name }), 200)).toEqual({ ...first, name });
    expect((await api.patch(`/api/projects/${second.id}`, { name: name.toUpperCase() })).status()).toBe(409);
    expect((await api.patch(`/api/projects/${second.id}`, { name: '   ' })).status()).toBe(422);
  });

  test('TC-API-06 DELETE is not offered for projects', async () => {
    const { id } = await api.createProject(unique('API'));
    expect((await request.delete(`${API_URL}/api/projects/${id}`, { headers: { Authorization: `Bearer ${api.token}` } })).status()).toBe(405);
  });

  test('TC-API-07 requests without a token get 401', async ({ playwright }) => {
    const anonymous = new TestPilotApi(await playwright.request.newContext());
    for (const url of ['/api/projects', '/api/auth/me', '/api/projects/1']) {
      expect((await anonymous.get(url)).status(), url).toBe(401);
    }
    await anonymous.request.dispose();
  });

  test('TC-API-08 another user gets 404, not 403', async ({ playwright }) => {
    const { id } = await api.createProject(unique('Private'));
    const other = new TestPilotApi(await playwright.request.newContext());
    const stranger = newCredentials();
    await body(await other.register(stranger), 201);
    await other.login(stranger);
    expect((await other.get(`/api/projects/${id}`)).status()).toBe(404);
    expect((await other.patch(`/api/projects/${id}`, { name: 'Stolen' })).status()).toBe(404);
    await other.request.dispose();
  });

  test('TC-API-09 session needs the authorization confirmation', async () => {
    const { id } = await api.createProject(unique('API'));
    await body(await api.uploadSpec(id, BOOKSTORE_SPEC), 201);
    await api.configureBookstore(id);
    const session = {
      scope: { operation_keys: ['GET /books'] },
      categories: ['positive'],
      strategies: { schema_rules: true, llm: false },
      authorization_confirmed: false,
    };
    const refused = await body(await api.post(`/api/projects/${id}/sessions`, session), 422);
    expect(refused.detail.reasons).toEqual(['authorization_not_confirmed']);

    const created = await body(await api.post(`/api/projects/${id}/sessions`, { ...session, authorization_confirmed: true }), 201);
    const run = await body(await api.post(`/api/sessions/${created.session_id}/run`), 200);
    expect(run).toMatchObject({ status: 'completed', total: 1, passed: 1 });
    expect((await api.post(`/api/sessions/${created.session_id}/run`)).status()).toBe(409);
  });

  test.describe('known defects', { tag: '@defect' }, () => {
    test('TC-API-10 NUL character in a project name gets 422', async () => {
      test.fail(true, 'DEF-01: the server answers 500');
      expect((await api.post('/api/projects', { name: 'bad\u0000name' })).status()).toBe(422);
    });
    test('TC-API-11 project id above the integer range gets 404 or 422', async () => {
      test.fail(true, 'DEF-02: the server answers 500');
      expect([404, 422]).toContain((await api.get('/api/projects/99999999999')).status());
    });
  });
});
