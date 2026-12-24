import { test as base, expect } from '@playwright/test';
import { body, bookstoreToken } from '../../utils/api-client';
import { BOOKSTORE_URL } from '../../utils/env';

/** Tests of the bookstore API that ships with TestPilot. Its contract is demo_target_api/openapi.yaml. */
const test = base.extend<{ alice: { Authorization: string }; bob: { Authorization: string } }>({
  baseURL: BOOKSTORE_URL,
  alice: async ({ request }, use) => use({ Authorization: `Bearer ${await bookstoreToken(request, 'alice')}` }),
  bob: async ({ request }, use) => use({ Authorization: `Bearer ${await bookstoreToken(request, 'bob')}` }),
});

const book = { title: 'Playwright in Practice', author: 'A. Tester', price: 25.5, genre: 'science', stock: 10 };

test.describe('Bookstore API', { tag: ['@api', '@regression'] }, () => {
  test('TC-BK-01 GET /books filters and limits', { tag: '@smoke' }, async ({ request }) => {
    const books = await body(await request.get('/books', { params: { genre: 'fiction', limit: 1 } }), 200);
    expect(books).toHaveLength(1);
    expect(books[0]).toMatchObject({ genre: 'fiction', id: expect.any(Number) });
    expect((await request.get('/books', { params: { limit: 51 } })).status()).toBe(422);
  });

  test('TC-BK-02 POST /books creates a book', async ({ request, alice }) => {
    const created = await body(await request.post('/books', { headers: alice, data: book }), 201);
    expect(created).toEqual({ id: expect.any(Number), ...book });
    expect(await body(await request.get(`/books/${created.id}`), 200)).toEqual(created);
    expect((await request.post('/books', { data: book })).status()).toBe(401);
  });

  test('TC-BK-03 DELETE cancels an order and can be repeated', async ({ request, alice, bob }) => {
    const order = await (await request.post('/orders', { headers: alice, data: { bookId: 1, quantity: 2 } })).json();
    expect(order).toMatchObject({ quantity: 2, total: 25.98, status: 'placed' });
    expect((await request.delete(`/orders/${order.id}`, { headers: bob })).status()).toBe(404);
    expect((await request.delete(`/orders/${order.id}`, { headers: alice })).status()).toBe(204);
    expect((await request.delete(`/orders/${order.id}`, { headers: alice })).status()).toBe(204);
    const after = await body(await request.get(`/orders/${order.id}`, { headers: alice }), 200);
    expect(after.status).toBe('cancelled');
  });

  // The project team planted these bugs on purpose. Each test states the contract, so it is expected to fail.
  test.describe('planted bugs', { tag: '@defect' }, () => {
    test.beforeEach(({}, testInfo) => {
      testInfo.annotations.push({ type: 'planted bug', description: testInfo.title });
      test.fail();
    });

    test('TC-BK-04 BUG-01 empty title gets 422', async ({ request, alice }) => {
      expect((await request.post('/books', { headers: alice, data: { ...book, title: '' } })).status()).toBe(422);
    });
    test('TC-BK-05 BUG-02 unknown book gets 404', async ({ request }) => {
      expect((await request.get('/books/999999')).status()).toBe(404);
    });
    test('TC-BK-06 BUG-03 new order gets 201', async ({ request, alice }) => {
      expect((await request.post('/orders', { headers: alice, data: { bookId: 1, quantity: 1 } })).status()).toBe(201);
    });
    test('TC-BK-07 BUG-04 order total is a number', async ({ request, alice }) => {
      const order = await (await request.post('/orders', { headers: alice, data: { bookId: 1, quantity: 1 } })).json();
      const read = await body(await request.get(`/orders/${order.id}`, { headers: alice }), 200);
      expect(typeof read.total).toBe('number');
    });
    test('TC-BK-08 BUG-05 maximum quantity 100 is accepted', async ({ request, alice }) => {
      expect((await request.post('/orders', { headers: alice, data: { bookId: 1, quantity: 100 } })).ok()).toBe(true);
    });
    test("TC-BK-09 BUG-06 bob cannot read alice's order", async ({ request, alice, bob }) => {
      const order = await (await request.post('/orders', { headers: alice, data: { bookId: 1, quantity: 1 } })).json();
      expect((await request.get(`/orders/${order.id}`, { headers: bob })).status()).toBe(404);
    });
  });
});
