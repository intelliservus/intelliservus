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
import { MembersPage } from '@/features/workspaces/members-page';
import { WorkspaceDetailPage } from '@/features/workspaces/workspace-detail-page';
import { WorkspacesPage } from '@/features/workspaces/workspaces-page';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const platform: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '平台管理员' },
  scope: 'platform',
  tenantId: null,
  permissions: ['workspace:read', 'workspace:manage', 'member:manage'],
};

const tenantAdmin: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '租户管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['workspace:read', 'workspace:manage', 'member:manage'],
};

const readOnly: SessionState = {
  status: 'authenticated',
  user: { id: 'u3', displayName: '只读用户' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['workspace:read'],
};

function errorEnvelope(code: string, details: Record<string, unknown> = {}) {
  return {
    error: { code, message: '测试错误', details, retryable: false, trace_id: 't1' },
  };
}

function renderAt(session: SessionState, path = '/workspaces') {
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
              <Route path="/workspaces" element={<WorkspacesPage />} />
              <Route path="/workspaces/:workspaceId" element={<WorkspaceDetailPage />} />
              <Route
                path="/workspaces/:workspaceId/members"
                element={<MembersPage />}
              />
            </Routes>
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

function tenantsHandler(tenants: unknown[]) {
  return http.get('*/api/v1/tenants', () =>
    HttpResponse.json({ data: tenants, meta: { request_id: 'r' } }),
  );
}

describe('工作空间页面', () => {
  it('平台管理员先选择租户，再加载该租户的工作空间', async () => {
    let receivedTenant: string | null = null;
    server.use(
      tenantsHandler([{ id: 't1', name: '租户 A', status: 'active' }]),
      http.get('*/api/v1/workspaces', ({ request }) => {
        receivedTenant = new URL(request.url).searchParams.get('tenant_id');
        return HttpResponse.json({
          data: [{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }],
          meta: { request_id: 'r' },
        });
      }),
    );

    renderAt(platform);
    await waitFor(() => expect(screen.getByText('请选择租户')).toBeDefined());

    await userEvent.selectOptions(screen.getByLabelText('目标租户'), 't1');

    await waitFor(() => expect(screen.getByText('空间 A')).toBeDefined());
    expect(receivedTenant).toBe('t1');
  });

  it('租户管理员自动使用本租户并看到创建入口', async () => {
    server.use(
      http.get('*/api/v1/workspaces', ({ request }) => {
        expect(new URL(request.url).searchParams.get('tenant_id')).toBe('t1');
        return HttpResponse.json({
          data: [{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }],
          meta: { request_id: 'r' },
        });
      }),
    );

    renderAt(tenantAdmin);

    await waitFor(() => expect(screen.getByText('空间 A')).toBeDefined());
    expect(screen.queryByLabelText('目标租户')).toBeNull();
    expect(screen.getByRole('button', { name: '创建工作空间' })).toBeDefined();
  });

  it('创建工作空间后列表出现新项', async () => {
    const workspaces = [{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }];
    server.use(
      http.get('*/api/v1/workspaces', () =>
        HttpResponse.json({ data: workspaces, meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/workspaces', async ({ request }) => {
        const body = (await request.json()) as { name: string };
        const created = { id: 'w2', tenantId: 't1', name: body.name, status: 'active' };
        workspaces.push(created);
        return HttpResponse.json({ data: created, meta: { request_id: 'r2' } }, { status: 201 });
      }),
    );

    renderAt(tenantAdmin);
    await waitFor(() => expect(screen.getByText('空间 A')).toBeDefined());

    await userEvent.type(screen.getByLabelText('工作空间名称'), '空间 B');
    await userEvent.click(screen.getByRole('button', { name: '创建工作空间' }));

    await waitFor(() => expect(screen.getByText('空间 B')).toBeDefined());
  });

  it('创建工作空间的参数错误映射到字段', async () => {
    server.use(
      http.get('*/api/v1/workspaces', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/workspaces', () =>
        HttpResponse.json(
          errorEnvelope('PARAM_INVALID', { fields: { name: '名称已存在' } }),
          { status: 400 },
        ),
      ),
    );

    renderAt(tenantAdmin);
    await waitFor(() => expect(screen.getByText('暂无工作空间')).toBeDefined());

    await userEvent.type(screen.getByLabelText('工作空间名称'), '重复空间');
    await userEvent.click(screen.getByRole('button', { name: '创建工作空间' }));

    await waitFor(() => expect(screen.getByText('名称已存在')).toBeDefined());
  });

  it('详情页保存名称', async () => {
    let patched = false;
    server.use(
      http.get('*/api/v1/workspaces/w1', () =>
        HttpResponse.json({
          data: { id: 'w1', tenantId: 't1', name: '旧空间', status: 'active' },
          meta: { request_id: 'r' },
        }),
      ),
      http.patch('*/api/v1/workspaces/w1', () => {
        patched = true;
        return HttpResponse.json({
          data: { id: 'w1', tenantId: 't1', name: '新空间', status: 'active' },
          meta: { request_id: 'r2' },
        });
      }),
      http.get('*/api/v1/workspaces', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r3' } }),
      ),
    );

    renderAt(tenantAdmin, '/workspaces/w1');
    await waitFor(() => expect(screen.getByDisplayValue('旧空间')).toBeDefined());

    await userEvent.clear(screen.getByLabelText('工作空间名称'));
    await userEvent.type(screen.getByLabelText('工作空间名称'), '新空间');
    await userEvent.click(screen.getByRole('button', { name: '保存' }));

    await waitFor(() => expect(patched).toBe(true));
  });

  it('只读用户看不到创建工作空间与删除入口', async () => {
    server.use(
      http.get('*/api/v1/workspaces', () =>
        HttpResponse.json({
          data: [{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }],
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderAt(readOnly);
    await waitFor(() => expect(screen.getByText('空间 A')).toBeDefined());

    expect(screen.queryByRole('button', { name: '创建工作空间' })).toBeNull();
    expect(screen.queryByRole('button', { name: '删除' })).toBeNull();
  });

  it('删除工作空间需要确认，取消不发请求', async () => {
    const deleteCalls: string[] = [];
    server.use(
      http.get('*/api/v1/workspaces', () =>
        HttpResponse.json({
          data: [{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }],
          meta: { request_id: 'r' },
        }),
      ),
      http.delete('*/api/v1/workspaces/:id', ({ params }) => {
        deleteCalls.push(String(params.id));
        return new HttpResponse(null, { status: 204 });
      }),
    );

    renderAt(tenantAdmin);
    await waitFor(() => expect(screen.getByText('空间 A')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '删除' }));
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: '取消' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(deleteCalls).toEqual([]);
  });
});

describe('成员页面', () => {
  it('列表为空时显示空态', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/members', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
    );

    renderAt(tenantAdmin, '/workspaces/w1/members');

    await waitFor(() => expect(screen.getByText('暂无成员')).toBeDefined());
  });

  it('列表失败显示可重试错误', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/members', () =>
        HttpResponse.json(errorEnvelope('SYS_INTERNAL'), { status: 500 }),
      ),
    );

    renderAt(tenantAdmin, '/workspaces/w1/members');

    const alert = await screen.findByRole('alert');
    expect(within(alert).getByRole('button', { name: '重试' })).toBeDefined();
  });

  it('修改成员角色调用接口', async () => {
    let receivedRole: string | null = null;
    server.use(
      http.get('*/api/v1/workspaces/w1/members', () =>
        HttpResponse.json({
          data: [
            { userId: 'u1', roleName: 'agent', displayName: '客服甲' },
            { userId: 'u2', roleName: 'tenant_admin', displayName: '管理员乙' },
          ],
          meta: { request_id: 'r' },
        }),
      ),
      http.patch('*/api/v1/workspaces/w1/members/u1', async ({ request }) => {
        const body = (await request.json()) as { role: string };
        receivedRole = body.role;
        return HttpResponse.json({
          data: { userId: 'u1', roleName: body.role },
          meta: { request_id: 'r2' },
        });
      }),
    );

    renderAt(tenantAdmin, '/workspaces/w1/members');
    await waitFor(() => expect(screen.getByText('客服甲')).toBeDefined());

    await userEvent.selectOptions(screen.getByLabelText('角色 u1'), 'tenant_admin');

    await waitFor(() => expect(receivedRole).toBe('tenant_admin'));
  });

  it('只读用户看不到角色与移除入口', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/members', () =>
        HttpResponse.json({
          data: [{ userId: 'u1', roleName: 'agent', displayName: '客服甲' }],
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderAt(readOnly, '/workspaces/w1/members');
    await waitFor(() => expect(screen.getByText('客服甲')).toBeDefined());

    expect(screen.queryByLabelText('角色 u1')).toBeNull();
    expect(screen.queryByRole('button', { name: '移除' })).toBeNull();
  });

  it('移除成员需要确认，取消不发请求', async () => {
    const deleteCalls: string[] = [];
    server.use(
      http.get('*/api/v1/workspaces/w1/members', () =>
        HttpResponse.json({
          data: [{ userId: 'u1', roleName: 'agent', displayName: '客服甲' }],
          meta: { request_id: 'r' },
        }),
      ),
      http.delete('*/api/v1/workspaces/w1/members/:userId', ({ params }) => {
        deleteCalls.push(String(params.userId));
        return new HttpResponse(null, { status: 204 });
      }),
    );

    renderAt(tenantAdmin, '/workspaces/w1/members');
    await waitFor(() => expect(screen.getByText('客服甲')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '移除' }));
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: '取消' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(deleteCalls).toEqual([]);
  });
});
