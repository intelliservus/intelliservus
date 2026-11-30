import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { SessionProvider, type SessionState } from '@/app/session';
import { ModelsPage } from '@/features/models/models-page';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const platform: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '平台管理员' },
  scope: 'platform',
  tenantId: null,
  permissions: ['model:read', 'model:manage'],
};

const tenantUser: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '租户用户' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['model:read'],
};

function errorEnvelope(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 't1' },
  };
}

const provider = {
  id: 'p1',
  name: 'anthropic-main',
  kind: 'anthropic',
  baseUrl: 'https://api.anthropic.com',
  apiKeyMask: '****1234',
  status: 'active',
  createdAt: '2026-11-30T10:00:00Z',
};

const config = {
  id: 'c1',
  name: 'default',
  providerId: 'p1',
  modelName: 'claude-sonnet-5-5',
  temperature: 0.2,
  maxTokens: 1024,
  status: 'active',
  createdAt: '2026-11-30T10:00:00Z',
};

function renderModels(session: SessionState) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={createApiClient()}>
        <SessionProvider value={session}>
          <MemoryRouter>
            <ModelsPage />
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

describe('模型页面', () => {
  it('展示供应商掩码与模型配置', async () => {
    server.use(
      http.get('*/api/v1/model-providers', () =>
        HttpResponse.json({ data: [provider], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/model-configs', () =>
        HttpResponse.json({ data: [config], meta: { request_id: 'r' } }),
      ),
    );

    renderModels(platform);

    await waitFor(() => expect(screen.getAllByText('anthropic-main').length).toBeGreaterThan(0));
    expect(screen.getByText('****1234')).toBeDefined();
    expect(screen.queryByText('sk-secret')).toBeNull();
    expect(screen.getByText('default')).toBeDefined();
  });

  it('创建供应商后列表更新', async () => {
    let providers = [provider];
    server.use(
      http.get('*/api/v1/model-providers', () =>
        HttpResponse.json({ data: providers, meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/model-configs', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/model-providers', async ({ request }) => {
        const body = (await request.json()) as {
          name: string;
          kind: 'anthropic' | 'openai';
          baseUrl: string;
        };
        const created = {
          ...provider,
          id: 'p2',
          name: body.name,
          kind: body.kind,
          baseUrl: body.baseUrl,
          apiKeyMask: '****abcd',
        };
        providers = [...providers, created];
        return HttpResponse.json({ data: created, meta: { request_id: 'r2' } }, { status: 201 });
      }),
    );

    renderModels(platform);
    await waitFor(() => expect(screen.getAllByText('anthropic-main').length).toBeGreaterThan(0));

    await userEvent.type(screen.getByLabelText('供应商名称'), 'openai-main');
    await userEvent.selectOptions(screen.getByLabelText('供应商类型'), 'openai');
    await userEvent.clear(screen.getByLabelText('Base URL'));
    await userEvent.type(screen.getByLabelText('Base URL'), 'https://api.openai.com');
    await userEvent.type(screen.getByLabelText('API Key'), 'sk-secret');
    await userEvent.click(screen.getByRole('button', { name: '创建供应商' }));

    await waitFor(() => expect(screen.getAllByText('openai-main').length).toBeGreaterThan(0));
    expect(screen.queryByText('sk-secret')).toBeNull();
  });

  it('供应商重名显示冲突错误', async () => {
    server.use(
      http.get('*/api/v1/model-providers', () =>
        HttpResponse.json({ data: [provider], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/model-configs', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/model-providers', () =>
        HttpResponse.json(errorEnvelope('RESOURCE_CONFLICT'), { status: 409 }),
      ),
    );

    renderModels(platform);
    await waitFor(() => expect(screen.getAllByText('anthropic-main').length).toBeGreaterThan(0));

    await userEvent.type(screen.getByLabelText('供应商名称'), 'anthropic-main');
    await userEvent.type(screen.getByLabelText('API Key'), 'sk-secret');
    await userEvent.click(screen.getByRole('button', { name: '创建供应商' }));

    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('测试错误'));
  });

  it('创建模型配置', async () => {
    let configs: Record<string, unknown>[] = [];
    server.use(
      http.get('*/api/v1/model-providers', () =>
        HttpResponse.json({ data: [provider], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/model-configs', () =>
        HttpResponse.json({ data: configs, meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/model-configs', async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        const created = {
          ...config,
          id: 'c2',
          name: String(body.name),
          modelName: String(body.modelName),
        };
        configs = [created];
        return HttpResponse.json({ data: created, meta: { request_id: 'r2' } }, { status: 201 });
      }),
    );

    renderModels(platform);
    await waitFor(() => expect(screen.getAllByText('anthropic-main').length).toBeGreaterThan(0));

    await userEvent.type(screen.getByLabelText('配置名称'), 'support');
    await userEvent.type(screen.getByLabelText('模型名'), 'claude-sonnet-5-5');
    await userEvent.click(screen.getByRole('button', { name: '创建配置' }));

    await waitFor(() => expect(screen.getByText('support')).toBeDefined());
  });

  it('非平台用户不渲染模型页面且不发请求', () => {
    renderModels(tenantUser);

    expect(screen.getByText('模型配置仅对平台管理员开放。')).toBeDefined();
    expect(screen.queryByText('创建供应商')).toBeNull();
  });
});
