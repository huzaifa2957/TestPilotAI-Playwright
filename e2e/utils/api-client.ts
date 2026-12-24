import { expect } from '@playwright/test';
import type { APIRequestContext, APIResponse } from '@playwright/test';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import type { Credentials } from './data';
import { API_URL, BOOKSTORE_URL } from './env';

export interface Project {
  id: number;
  name: string;
  description: string;
  status: string;
  base_url: string | null;
}

/** Thin client of the TestPilot REST API, used by API tests and to prepare data for UI tests. */
export class TestPilotApi {
  constructor(
    readonly request: APIRequestContext,
    public token = '',
  ) {}

  private headers() {
    return this.token ? { Authorization: `Bearer ${this.token}` } : undefined;
  }
  get = (url: string) => this.request.get(API_URL + url, { headers: this.headers() });
  post = (url: string, data?: unknown) => this.request.post(API_URL + url, { headers: this.headers(), data });
  put = (url: string, data: unknown) => this.request.put(API_URL + url, { headers: this.headers(), data });
  patch = (url: string, data: unknown) => this.request.patch(API_URL + url, { headers: this.headers(), data });

  register = (user: Credentials) =>
    this.post('/api/auth/register', {
      full_name: user.fullName,
      email: user.email,
      password: user.password,
      password_confirm: user.password,
    });

  /** Signs in and keeps the token for later calls. */
  async login(user: Credentials): Promise<string> {
    const res = await this.post('/api/auth/login', { email: user.email, password: user.password });
    expect(res.status(), 'sign in').toBe(200);
    this.token = (await res.json()).access_token;
    return this.token;
  }

  async createProject(name: string, description = ''): Promise<Project> {
    return body(await this.post('/api/projects', { name, description }), 201);
  }

  uploadSpec(projectId: number, file: string): Promise<APIResponse> {
    return this.request.post(`${API_URL}/api/projects/${projectId}/specifications`, {
      headers: this.headers(),
      multipart: {
        file: { name: path.basename(file), mimeType: 'application/octet-stream', buffer: readFileSync(file) },
      },
    });
  }

  /** Points the project at the bookstore API and gives it a valid bearer token of that API. */
  async configureBookstore(projectId: number): Promise<void> {
    await body(
      await this.put(`/api/projects/${projectId}/environment`, { environment_name: 'e2e', base_url: BOOKSTORE_URL }),
      200,
    );
    const token = await bookstoreToken(this.request);
    await body(await this.put(`/api/projects/${projectId}/auth`, { auth_type: 'bearer', token }), 200);
  }
}

/** Asserts the status and returns the parsed body. */
export async function body<T = any>(res: APIResponse, status: number): Promise<T> {
  expect(res.status(), `${res.url()} -> ${await res.text()}`).toBe(status);
  return (await res.json()) as T;
}

/** Signs in to the bookstore API with its published demo user. */
export async function bookstoreToken(request: APIRequestContext, who: 'alice' | 'bob' = 'alice'): Promise<string> {
  const password = { alice: 'alice-pass-1', bob: 'bob-pass-2' }[who];
  const res = await request.post(`${BOOKSTORE_URL}/auth/login`, { data: { username: who, password } });
  return (await body(res, 200)).access_token;
}
