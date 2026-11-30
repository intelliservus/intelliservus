import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { SessionProvider, type SessionState } from '@/app/session';
import { TenantDetailPage } from '@/features/tenants/tenant-detail-page';
import { TenantsPage } from '@/features/tenants/tenants-page';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const platform: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '平台管理员' },
  scope: 'platform',
  tenantId: null,
  permissions: ['tenant:read', 'tenant:manage'],
};

const tenantUser: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '租户管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['tenant:read'],
};

function errorEnvelope(code: string, details: Record<string, unknown> = {}) {
  return {
    error: { code, message: '测试错误', details, retryable: false, trace_id: 't1' },
  };
}

function renderAt(session: SessionState, path = '/tenants') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const api = createApiClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={api}>
        <SessionProvider value={session}>
          <MemoryRouter initialEntries={[path]}>
            <Routes>
              <Route path="/tenants" element={<TenantsPage />} />
              <Route path="/tenants/:tenantId" element={<TenantDetailPage />} />
            </Routes>
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

describe('租户页面', () => {
  it('平台管理员看到全部租户与创建入口', async () => {
    server.use(
      http.get('*/api/v1/tenants', () =>
        HttpResponse.json({
          data: [
            { id: 't1', name: '租户 A', status: 'active' },
            { id: 't2', name: '租户 B', status: 'active' },
          ],
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderAt(platform);

    await waitFor(() => expect(screen.getByText('租户 A')).toBeDefined());
    expect(screen.getByText('租户 B')).toBeDefined();
    expect(screen.getByRole('button', { name: '创建租户' })).toBeDefined();
    expect(screen.getAllByRole('button', { name: '删除' })).toHaveLength(2);
  });

  it('租户用户只看到本租户且没有创建删除入口', async () => {
    server.use(
      http.get('*/api/v1/tenants', () =>
        HttpResponse.json({
          data: [{ id: 't1', name: '租户 A', status: 'active' }],
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderAt(tenantUser);

    await waitFor(() => expect(screen.getByText('租户 A')).toBeDefined());
    expect(screen.queryByRole('button', { name: '创建租户' })).toBeNull();
    expect(screen.queryByRole('button', { name: '删除' })).toBeNull();
  });

  it('空列表显示空态', async () => {
    server.use(
      http.get('*/api/v1/tenants', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
    );

    renderAt(platform);

    await waitFor(() => expect(screen.getByText('暂无租户')).toBeDefined());
  });

  it('列表失败显示可重试错误', async () => {
    server.use(
      http.get('*/api/v1/tenants', () =>
        HttpResponse.json(errorEnvelope('SYS_INTERNAL'), { status: 500 }),
      ),
    );

    renderAt(platform);

    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('测试错误');
    expect(within(alert).getByRole('button', { name: '重试' })).toBeDefined();
  });

  it('创建成功后列表出现新租户', async () => {
    const tenants = [{ id: 't1', name: '租户 A', status: 'active' }];
    server.use(
      http.get('*/api/v1/tenants', () =>
        HttpResponse.json({ data: tenants, meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/tenants', async ({ request }) => {
        const body = (await request.json()) as { name: string };
        tenants.push({ id: 't2', name: body.name, status: 'active' });
        return HttpResponse.json(
          { data: { id: 't2', name: body.name, status: 'active' }, meta: { request_id: 'r2' } },
          { status: 201 },
        );
      }),
    );

    renderAt(platform);
    await waitFor(() => expect(screen.getByText('租户 A')).toBeDefined());

    await userEvent.type(screen.getByLabelText('租户名称'), '租户 B');
    await userEvent.click(screen.getByRole('button', { name: '创建租户' }));

    await waitFor(() => expect(screen.getByText('租户 B')).toBeDefined());
  });

  it('服务端 PARAM_INVALID 映射到名称字段', async () => {
    server.use(
      http.get('*/api/v1/tenants', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/tenants', () =>
        HttpResponse.json(
          errorEnvelope('PARAM_INVALID', { fields: { name: '名称已存在' } }),
          { status: 400 },
        ),
      ),
    );

    renderAt(platform);
    await waitFor(() => expect(screen.getByText('暂无租户')).toBeDefined());

    await userEvent.type(screen.getByLabelText('租户名称'), '重复租户');
    await userEvent.click(screen.getByRole('button', { name: '创建租户' }));

    await waitFor(() => expect(screen.getByText('名称已存在')).toBeDefined());
  });

  it('详情页加载并保存名称', async () => {
    let patched = false;
    server.use(
      http.get('*/api/v1/tenants/t1', () =>
        HttpResponse.json({
          data: { id: 't1', name: '旧名称', status: 'active' },
          meta: { request_id: 'r' },
        }),
      ),
      http.patch('*/api/v1/tenants/t1', () => {
        patched = true;
        return HttpResponse.json({
          data: { id: 't1', name: '新名称', status: 'active' },
          meta: { request_id: 'r2' },
        });
      }),
      http.get('*/api/v1/tenants', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r3' } }),
      ),
    );

    renderAt(platform, '/tenants/t1');
    await waitFor(() => expect(screen.getByDisplayValue('旧名称')).toBeDefined());

    await userEvent.clear(screen.getByLabelText('租户名称'));
    await userEvent.type(screen.getByLabelText('租户名称'), '新名称');
    await userEvent.click(screen.getByRole('button', { name: '保存' }));

    await waitFor(() => expect(patched).toBe(true));
  });

  it('删除需要确认，取消不发请求', async () => {
    const deleteCalls: string[] = [];
    server.use(
      http.get('*/api/v1/tenants', () =>
        HttpResponse.json({
          data: [{ id: 't1', name: '租户 A', status: 'active' }],
          meta: { request_id: 'r' },
        }),
      ),
      http.delete('*/api/v1/tenants/:id', ({ params }) => {
        deleteCalls.push(String(params.id));
        return new HttpResponse(null, { status: 204 });
      }),
    );

    renderAt(platform);
    await waitFor(() => expect(screen.getByText('租户 A')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '删除' }));
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: '取消' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(deleteCalls).toEqual([]);
  });
});
