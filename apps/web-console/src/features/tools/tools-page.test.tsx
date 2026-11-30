import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { SessionProvider, type SessionState } from '@/app/session';
import { ToolsPage } from '@/features/tools/tools-page';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
beforeEach(() => {
  server.use(
    http.get('*/api/v1/tools/t1/credentials', () =>
      HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
    ),
  );
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const manager: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '工具管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['tool:read', 'tool:manage'],
};

const reader: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '只读用户' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['tool:read'],
};

function errorEnvelope(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 't1' },
  };
}

const tool = {
  id: 't1',
  workspaceId: 'w1',
  name: '订单查询',
  description: '查询订单',
  status: 'active',
};

function renderTools(session: SessionState) {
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
            <ToolsPage />
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

async function selectWorkspaceAndOpenTool() {
  await waitFor(() => expect(screen.getByText('空间 A')).toBeDefined());
  await userEvent.selectOptions(screen.getByLabelText('工作空间'), 'w1');
  await waitFor(() => expect(screen.getByText('订单查询')).toBeDefined());
  await userEvent.click(screen.getByRole('button', { name: '打开' }));
}

describe('工具页面', () => {
  it('展示工具并创建', async () => {
    let tools = [tool];
    server.use(
      http.get('*/api/v1/workspaces/w1/tools', () =>
        HttpResponse.json({ data: tools, meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/workspaces/w1/tools', async ({ request }) => {
        const body = (await request.json()) as { name: string };
        const created = { ...tool, id: 't2', name: body.name };
        tools = [...tools, created];
        return HttpResponse.json({ data: created, meta: { request_id: 'r2' } }, { status: 201 });
      }),
    );

    renderTools(manager);
    await waitFor(() => expect(screen.getByText('空间 A')).toBeDefined());
    await userEvent.selectOptions(screen.getByLabelText('工作空间'), 'w1');
    await waitFor(() => expect(screen.getByText('订单查询')).toBeDefined());

    await userEvent.type(screen.getByLabelText('工具名称'), '退款查询');
    await userEvent.click(screen.getByRole('button', { name: '创建工具' }));

    await waitFor(() => expect(screen.getByText('退款查询')).toBeDefined());
  });

  it('重名显示冲突错误', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/tools', () =>
        HttpResponse.json({ data: [tool], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/workspaces/w1/tools', () =>
        HttpResponse.json(errorEnvelope('RESOURCE_CONFLICT'), { status: 409 }),
      ),
    );

    renderTools(manager);
    await waitFor(() => expect(screen.getByText('空间 A')).toBeDefined());
    await userEvent.selectOptions(screen.getByLabelText('工作空间'), 'w1');
    await waitFor(() => expect(screen.getByText('订单查询')).toBeDefined());

    await userEvent.type(screen.getByLabelText('工具名称'), '订单查询');
    await userEvent.click(screen.getByRole('button', { name: '创建工具' }));

    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('测试错误'));
  });

  it('创建工具版本', async () => {
    let received: Record<string, unknown> | null = null;
    server.use(
      http.get('*/api/v1/workspaces/w1/tools', () =>
        HttpResponse.json({ data: [tool], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/tools/t1/versions', async ({ request }) => {
        received = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json(
          {
            data: {
              id: 'v1',
              toolId: 't1',
              versionNo: 1,
              method: 'GET',
              urlTemplate: 'https://api.example.com/orders/{id}',
              requestSchema: {},
              responseSchema: {},
              responseFields: [],
              riskLevel: 'R1',
              timeoutMs: 15000,
              checksum: 'sha256:v1',
            },
            meta: { request_id: 'r2' },
          },
          { status: 201 },
        );
      }),
    );

    renderTools(manager);
    await selectWorkspaceAndOpenTool();

    await userEvent.click(screen.getByLabelText('地址模板'));
    await userEvent.paste('https://api.example.com/orders/{id}');
    await userEvent.selectOptions(screen.getByLabelText('风险等级'), 'R1');
    await userEvent.click(screen.getByRole('button', { name: '创建版本' }));

    await waitFor(() => expect(received).not.toBeNull());
    expect(received).toMatchObject({
      method: 'GET',
      url_template: 'https://api.example.com/orders/{id}',
      risk_level: 'R1',
    });
    await waitFor(() => expect(screen.getByText(/已创建版本 1/)).toBeDefined());
  });

  it('非法 JSON Schema 在提交前被拦截', async () => {
    let versionCalls = 0;
    server.use(
      http.get('*/api/v1/workspaces/w1/tools', () =>
        HttpResponse.json({ data: [tool], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/tools/t1/versions', () => {
        versionCalls += 1;
        return HttpResponse.json({ data: {}, meta: { request_id: 'r' } }, { status: 201 });
      }),
    );

    renderTools(manager);
    await selectWorkspaceAndOpenTool();

    await userEvent.clear(screen.getByLabelText('请求 Schema'));
    await userEvent.type(screen.getByLabelText('请求 Schema'), 'not-json');
    await userEvent.click(screen.getByRole('button', { name: '创建版本' }));

    await waitFor(() =>
      expect(screen.getByRole('alert').textContent).toContain('请求 Schema 不是合法 JSON'),
    );
    expect(versionCalls).toBe(0);
  });

  it('工具测试成功显示结果', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/tools', () =>
        HttpResponse.json({ data: [tool], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/tools/t1/test', () =>
        HttpResponse.json({
          data: { executionId: 'e1', state: 'SUCCEEDED', result: { ok: true } },
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderTools(manager);
    await selectWorkspaceAndOpenTool();

    await userEvent.click(screen.getByRole('button', { name: '执行测试' }));

    await waitFor(() => expect(screen.getByText(/SUCCEEDED/)).toBeDefined());
  });

  it('TIMEOUT_UNKNOWN 提示结果未知', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/tools', () =>
        HttpResponse.json({ data: [tool], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/tools/t1/test', () =>
        HttpResponse.json(errorEnvelope('TOOL_TIMEOUT_UNKNOWN'), { status: 504 }),
      ),
    );

    renderTools(manager);
    await selectWorkspaceAndOpenTool();

    await userEvent.click(screen.getByRole('button', { name: '执行测试' }));

    await waitFor(() =>
      expect(screen.getByRole('alert').textContent).toContain('结果未知'),
    );
  });

  it('创建凭证只显示掩码，吊销需确认', async () => {
    let credentials: Record<string, unknown>[] = [];
    let deleteCalls = 0;
    server.use(
      http.get('*/api/v1/workspaces/w1/tools', () =>
        HttpResponse.json({ data: [tool], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/tools/t1/credentials', () =>
        HttpResponse.json({ data: credentials, meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/tools/t1/credentials', async ({ request }) => {
        const body = (await request.json()) as { allowed_host: string; secret: string };
        const created = {
          id: 'c1',
          toolId: 't1',
          mask: '****abcd',
          allowedHost: body.allowed_host,
          status: 'active',
        };
        credentials = [created];
        return HttpResponse.json({ data: created, meta: { request_id: 'r2' } }, { status: 201 });
      }),
      http.delete('*/api/v1/tools/t1/credentials/c1', () => {
        deleteCalls += 1;
        return new HttpResponse(null, { status: 204 });
      }),
    );

    renderTools(manager);
    await selectWorkspaceAndOpenTool();

    await userEvent.type(screen.getByLabelText('凭证 Secret'), 'sk-secret');
    await userEvent.type(screen.getByLabelText('允许域名'), 'api.example.com');
    await userEvent.click(screen.getByRole('button', { name: '创建凭证' }));

    await waitFor(() => expect(screen.getByText('****abcd')).toBeDefined());
    expect(screen.queryByText('sk-secret')).toBeNull();

    await userEvent.click(screen.getByRole('button', { name: '吊销' }));
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: '取消' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(deleteCalls).toBe(0);
  });

  it('只读用户看不到版本、测试与凭证写操作', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/tools', () =>
        HttpResponse.json({ data: [tool], meta: { request_id: 'r' } }),
      ),
    );

    renderTools(reader);
    await selectWorkspaceAndOpenTool();

    expect(screen.queryByRole('button', { name: '创建版本' })).toBeNull();
    expect(screen.queryByRole('button', { name: '执行测试' })).toBeNull();
    expect(screen.queryByRole('button', { name: '创建凭证' })).toBeNull();
  });
});
