import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { SessionProvider, type SessionState } from '@/app/session';
import { IdentityPage } from '@/features/identity/identity-page';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const manager: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '身份管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['identity:read', 'identity:manage'],
};

const reader: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '只读用户' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['identity:read'],
};

function errorEnvelope(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 't1' },
  };
}

function config(overrides: Record<string, unknown> = {}) {
  return {
    issuers: [
      {
        issuer: 'https://idp.example.com',
        jwksUrl: 'https://idp.example.com/jwks',
        algorithms: ['ES256'],
      },
    ],
    widgetSecrets: [
      { channelId: 'ch1', configured: false },
      { channelId: 'ch2', configured: true },
    ],
    ...overrides,
  };
}

const link = {
  id: 'l1',
  contactId: 'c1',
  customerIdentityId: 'ci1',
  source: 'enterprise_sso',
  status: 'active',
  verifiedAt: '2026-11-30T10:00:00Z',
  expiresAt: '2026-12-30T10:00:00Z',
};

function renderIdentity(session: SessionState) {
  server.use(
    http.get('*/api/v1/workspaces', () =>
      HttpResponse.json({
        data: [{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }],
        meta: { request_id: 'r' },
      }),
    ),
  );
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={createApiClient()}>
        <SessionProvider value={session}>
          <MemoryRouter>
            <IdentityPage />
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

async function selectWorkspace() {
  await waitFor(() => expect(screen.getByText('空间 A')).toBeDefined());
  await userEvent.selectOptions(screen.getByLabelText('工作空间'), 'w1');
}

describe('身份页面', () => {
  it('展示身份配置与身份链接', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/identity-config', () =>
        HttpResponse.json({ data: config(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/identity-links', () =>
        HttpResponse.json({ data: [link], meta: { request_id: 'r' } }),
      ),
    );

    renderIdentity(manager);
    await selectWorkspace();

    await waitFor(() => expect(screen.getByDisplayValue('https://idp.example.com')).toBeDefined());
    expect(screen.getByText('未配置')).toBeDefined();
    expect(screen.getByText('已配置')).toBeDefined();
    expect(screen.getByText('c1')).toBeDefined();
    expect(screen.getByText('enterprise_sso')).toBeDefined();
  });

  it('新增 issuer 后整体保存', async () => {
    let body: Record<string, unknown> | null = null;
    server.use(
      http.get('*/api/v1/workspaces/w1/identity-config', () =>
        HttpResponse.json({ data: config(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/identity-links', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.put('*/api/v1/workspaces/w1/identity-config', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ data: config(), meta: { request_id: 'r2' } });
      }),
    );

    renderIdentity(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByDisplayValue('https://idp.example.com')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '添加 issuer' }));
    await userEvent.type(screen.getByLabelText('issuer 2'), 'https://idp2.example.com');
    await userEvent.type(screen.getByLabelText('JWKS URL 2'), 'https://idp2.example.com/jwks');
    await userEvent.click(screen.getByRole('button', { name: '保存配置' }));

    await waitFor(() => expect(body).not.toBeNull());
    expect(body!.issuers).toEqual([
      {
        issuer: 'https://idp.example.com',
        jwks_url: 'https://idp.example.com/jwks',
        algorithms: ['ES256'],
      },
      {
        issuer: 'https://idp2.example.com',
        jwks_url: 'https://idp2.example.com/jwks',
        algorithms: ['ES256'],
      },
    ]);
    await waitFor(() => expect(screen.getByText('身份配置已保存')).toBeDefined());
  });

  it('删除 issuer 后整体保存', async () => {
    let body: Record<string, unknown> | null = null;
    server.use(
      http.get('*/api/v1/workspaces/w1/identity-config', () =>
        HttpResponse.json({ data: config(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/identity-links', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.put('*/api/v1/workspaces/w1/identity-config', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ data: config(), meta: { request_id: 'r2' } });
      }),
    );

    renderIdentity(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByDisplayValue('https://idp.example.com')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '删除' }));
    await userEvent.click(screen.getByRole('button', { name: '保存配置' }));

    await waitFor(() => expect(body).not.toBeNull());
    expect(body!.issuers).toEqual([]);
  });

  it('JWKS URL 非法时显示错误并保留输入', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/identity-config', () =>
        HttpResponse.json({ data: config(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/identity-links', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.put('*/api/v1/workspaces/w1/identity-config', () =>
        HttpResponse.json(errorEnvelope('PARAM_INVALID'), { status: 400 }),
      ),
    );

    renderIdentity(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByDisplayValue('https://idp.example.com')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '保存配置' }));

    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('测试错误'));
    expect(screen.getByDisplayValue('https://idp.example.com')).toBeDefined();
  });

  it('填写密钥才提交，未填写渠道被省略', async () => {
    let body: Record<string, unknown> | null = null;
    server.use(
      http.get('*/api/v1/workspaces/w1/identity-config', () =>
        HttpResponse.json({ data: config(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/identity-links', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.put('*/api/v1/workspaces/w1/identity-config', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ data: config(), meta: { request_id: 'r2' } });
      }),
    );

    renderIdentity(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByLabelText('Widget 密钥 ch1')).toBeDefined());

    await userEvent.type(screen.getByLabelText('Widget 密钥 ch1'), 'super-secret');
    await userEvent.click(screen.getByRole('button', { name: '保存配置' }));

    await waitFor(() => expect(body).not.toBeNull());
    expect(body!.widget_secrets).toEqual([
      { channel_id: 'ch1', secret: 'super-secret' },
    ]);
    expect(screen.queryByText('super-secret')).toBeNull();
  });

  it('密钥存储不可用时显示错误', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/identity-config', () =>
        HttpResponse.json({ data: config(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/identity-links', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.put('*/api/v1/workspaces/w1/identity-config', () =>
        HttpResponse.json(errorEnvelope('SYS_DEPENDENCY_UNAVAILABLE'), { status: 503 }),
      ),
    );

    renderIdentity(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByLabelText('Widget 密钥 ch1')).toBeDefined());

    await userEvent.type(screen.getByLabelText('Widget 密钥 ch1'), 'secret');
    await userEvent.click(screen.getByRole('button', { name: '保存配置' }));

    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('测试错误'));
  });

  it('吊销身份链接需要确认，取消不发请求', async () => {
    let deleteCalls = 0;
    server.use(
      http.get('*/api/v1/workspaces/w1/identity-config', () =>
        HttpResponse.json({ data: config(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/identity-links', () =>
        HttpResponse.json({ data: [link], meta: { request_id: 'r' } }),
      ),
      http.delete('*/api/v1/workspaces/w1/identity-links/l1', () => {
        deleteCalls += 1;
        return new HttpResponse(null, { status: 204 });
      }),
    );

    renderIdentity(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('c1')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '吊销' }));
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: '取消' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(deleteCalls).toBe(0);
  });

  it('空身份链接显示空态', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/identity-config', () =>
        HttpResponse.json({ data: config(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/identity-links', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
    );

    renderIdentity(manager);
    await selectWorkspace();

    await waitFor(() => expect(screen.getByText('暂无身份链接')).toBeDefined());
  });

  it('只读用户看不到保存与吊销入口', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/identity-config', () =>
        HttpResponse.json({ data: config(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/identity-links', () =>
        HttpResponse.json({ data: [link], meta: { request_id: 'r' } }),
      ),
    );

    renderIdentity(reader);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('c1')).toBeDefined());

    expect(screen.queryByRole('button', { name: '保存配置' })).toBeNull();
    expect(screen.queryByRole('button', { name: '吊销' })).toBeNull();
    expect((screen.getByLabelText('issuer 1') as HTMLInputElement).disabled).toBe(true);
  });
});
