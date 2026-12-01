import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, useLocation } from 'react-router';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { ScopeProvider, useScope } from '@/app/scope';
import { ScopeBreadcrumb } from '@/app/scope-switcher';
import { SessionProvider, type SessionState } from '@/app/session';

const server = setupServer();
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const platform: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '平台管理员' },
  scope: 'platform',
  tenantId: null,
  permissions: ['overview:read', 'tenant:read', 'workspace:read'],
};

const tenant: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '租户管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['overview:read', 'workspace:read'],
};

function ok(data: unknown) {
  return HttpResponse.json({ data, meta: { request_id: 'r' } });
}

function handlers() {
  return [
    http.get('*/api/v1/tenants', () => ok([
      { id: 't1', name: '租户 A', status: 'active' },
      { id: 't2', name: '租户 B', status: 'active' },
    ])),
    http.get('*/api/v1/workspaces', ({ request }) => {
      const tenantId = new URL(request.url).searchParams.get('tenant_id');
      if (tenantId === 't2') {
        return ok([{ id: 'w2', tenantId: 't2', name: '空间 B', status: 'active' }]);
      }
      return ok([{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }]);
    }),
  ];
}

function Probe() {
  const scope = useScope();
  const location = useLocation();
  return (
    <div data-testid="probe">
      {`${scope.status}|${scope.tenantId ?? '-'}|${scope.workspaceId ?? '-'}|${scope.error ?? '-'}|${location.search}`}
    </div>
  );
}

function renderScope(session: SessionState, path = '/channels') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={createApiClient()}>
        <SessionProvider value={session}>
          <MemoryRouter initialEntries={[path]}>
            <ScopeProvider>
              <ScopeBreadcrumb />
              <Probe />
            </ScopeProvider>
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

describe('全局范围上下文', () => {
  it('平台管理员选择租户后加载工作空间，并写入 URL', async () => {
    server.use(...handlers());
    renderScope(platform);

    await userEvent.click(screen.getByRole('button', { name: '切换范围' }));
    expect(screen.getByRole('button', { name: '切换范围' }).getAttribute('aria-expanded')).toBe('true');
    await waitFor(() =>
      expect(screen.getByRole('option', { name: '租户 B' })).toBeDefined(),
    );
    await userEvent.selectOptions(screen.getByLabelText('租户'), 't2');

    await waitFor(() =>
      expect(screen.getByRole('option', { name: '空间 B' })).toBeDefined(),
    );
    await userEvent.selectOptions(screen.getByLabelText('工作空间'), 'w2');
    expect(screen.queryByLabelText('租户')).toBeNull();

    await waitFor(() =>
      expect(screen.getByTestId('probe').textContent).toContain('ready|t2|w2'),
    );
    expect(screen.getByTestId('probe').textContent).toContain(
      'tenant=t2&workspace=w2',
    );
  });

  it('从 URL 还原平台范围', async () => {
    server.use(...handlers());
    renderScope(platform, '/channels?tenant=t1&workspace=w1');

    await waitFor(() =>
      expect(screen.getByTestId('probe').textContent).toContain('ready|t1|w1'),
    );
  });

  it('租户管理员忽略 URL 中的其他租户', async () => {
    server.use(...handlers());
    renderScope(tenant, '/channels?tenant=t2&workspace=w1');

    await waitFor(() =>
      expect(screen.getByTestId('probe').textContent).toContain('ready|t1|w1'),
    );
  });

  it('不可访问的工作空间显示无效状态', async () => {
    server.use(...handlers());
    renderScope(tenant, '/channels?workspace=missing');

    await waitFor(() =>
      expect(screen.getByTestId('probe').textContent).toContain('invalid|t1|-'),
    );
    await userEvent.click(screen.getByRole('button', { name: '切换范围' }));
    expect(screen.getByRole('alert')).toBeDefined();
  });

  it('未选择工作空间时保持 ready 且 workspace 为空', async () => {
    server.use(...handlers());
    renderScope(platform, '/channels?tenant=t1');

    await waitFor(() =>
      expect(screen.getByTestId('probe').textContent).toContain('ready|t1|-'),
    );
  });
});
