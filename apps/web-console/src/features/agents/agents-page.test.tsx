import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { ScopeTestProvider, createScope } from '@/test/scope';
import { SessionProvider, type SessionState } from '@/app/session';
import { AgentDetailPage } from '@/features/agents/agent-detail-page';
import { AgentsPage } from '@/features/agents/agents-page';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
beforeEach(() => {
  server.use(
    http.get('*/api/v1/workspaces/w1/knowledge-bases', () =>
      HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
    ),
    http.get('*/api/v1/workspaces/w1/tools', () =>
      HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
    ),
    http.get('*/api/v1/workspaces/w1/channels', () =>
      HttpResponse.json({
        data: { mapping: null, channels: [] },
        meta: { request_id: 'r' },
      }),
    ),
  );
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const manager: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: 'Agent 管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['agent:read', 'agent:manage'],
};

const reader: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '只读用户' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['agent:read'],
};

function errorEnvelope(code: string, details: Record<string, unknown> = {}) {
  return {
    error: { code, message: '测试错误', details, retryable: false, trace_id: 't1' },
  };
}

function agent(overrides: Record<string, unknown> = {}) {
  return {
    id: 'a1',
    workspaceId: 'w1',
    name: 'Agent A',
    status: 'active',
    activeVersionId: null,
    draftSnapshot: {
      schema_version: 1,
      instructions: '你是客服',
      sop: '',
      autonomy: 'A0',
      model: { provider: 'anthropic', name: 'm', temperature: 0.2, max_tokens: 1024 },
      handoff_policy: { timeout_minutes: 30, offline_message: '' },
    },
    ...overrides,
  };
}

function renderList(session: SessionState) {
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
            <ScopeTestProvider value={createScope({ workspaceId: 'w1' })}>
            <AgentsPage />
          </ScopeTestProvider>
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

function renderDetail(session: SessionState) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={createApiClient()}>
        <SessionProvider value={session}>
          <MemoryRouter initialEntries={['/agents/a1']}>
            <Routes>
              <Route path="/agents/:agentId" element={<AgentDetailPage />} />
            </Routes>
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}


describe('Agent 列表', () => {
  it('展示列表并创建 Agent', async () => {
    let list = [agent()];
    server.use(
      http.get('*/api/v1/workspaces/w1/agents', () =>
        HttpResponse.json({ data: list, meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/workspaces/w1/agents', async ({ request }) => {
        const body = (await request.json()) as { name: string };
        const created = agent({ id: 'a2', name: body.name });
        list = [...list, created];
        return HttpResponse.json({ data: created, meta: { request_id: 'r2' } }, { status: 201 });
      }),
    );

    renderList(manager);
    await waitFor(() => expect(screen.getByText('Agent A')).toBeDefined());

    await userEvent.type(screen.getByLabelText('Agent 名称'), 'Agent B');
    await userEvent.click(screen.getByRole('button', { name: '创建 Agent' }));

    await waitFor(() => expect(screen.getByText('Agent B')).toBeDefined());
  });

  it('重名显示冲突错误', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/agents', () =>
        HttpResponse.json({ data: [agent()], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/workspaces/w1/agents', () =>
        HttpResponse.json(errorEnvelope('RESOURCE_CONFLICT'), { status: 409 }),
      ),
    );

    renderList(manager);
    await waitFor(() => expect(screen.getByText('Agent A')).toBeDefined());

    await userEvent.type(screen.getByLabelText('Agent 名称'), 'Agent A');
    await userEvent.click(screen.getByRole('button', { name: '创建 Agent' }));

    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('测试错误'));
  });

  it('只读用户看不到创建入口', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/agents', () =>
        HttpResponse.json({ data: [agent()], meta: { request_id: 'r' } }),
      ),
    );

    renderList(reader);
    await waitFor(() => expect(screen.getByText('Agent A')).toBeDefined());

    expect(screen.queryByRole('button', { name: '创建 Agent' })).toBeNull();
  });
});

describe('Agent 详情', () => {
  it('加载草稿并保存', async () => {
    let patched: Record<string, unknown> | null = null;
    server.use(
      http.get('*/api/v1/agents/a1', () =>
        HttpResponse.json({ data: agent(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agents/a1/versions', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.patch('*/api/v1/agents/a1', async ({ request }) => {
        patched = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ data: agent(), meta: { request_id: 'r2' } });
      }),
    );

    renderDetail(manager);
    await waitFor(() => expect(screen.getByDisplayValue('你是客服')).toBeDefined());

    await userEvent.clear(screen.getByLabelText('Agent 指令'));
    await userEvent.type(screen.getByLabelText('Agent 指令'), '新指令');
    await userEvent.click(screen.getByRole('button', { name: '保存草稿' }));

    await waitFor(() => expect(patched).not.toBeNull());
    expect(patched).toMatchObject({ instructions: '新指令' });
  });

  it('服务端字段错误映射到指令字段', async () => {
    server.use(
      http.get('*/api/v1/agents/a1', () =>
        HttpResponse.json({ data: agent(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agents/a1/versions', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.patch('*/api/v1/agents/a1', () =>
        HttpResponse.json(
          errorEnvelope('PARAM_INVALID', { fields: { instructions: '指令过长' } }),
          { status: 400 },
        ),
      ),
    );

    renderDetail(manager);
    await waitFor(() => expect(screen.getByDisplayValue('你是客服')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '保存草稿' }));

    await waitFor(() => expect(screen.getByText('指令过长')).toBeDefined());
  });

  it('创建版本后出现新版本', async () => {
    const versions: Record<string, unknown>[] = [];
    server.use(
      http.get('*/api/v1/agents/a1', () =>
        HttpResponse.json({ data: agent(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agents/a1/versions', () =>
        HttpResponse.json({ data: versions, meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/agents/a1/versions', () => {
        const created = {
          id: 'v1',
          agentId: 'a1',
          versionNo: 1,
          snapshot: agent().draftSnapshot,
          checksum: 'sha256:v1',
          createdAt: '2026-11-30T10:00:00Z',
          active: false,
        };
        versions.push(created);
        return HttpResponse.json({ data: created, meta: { request_id: 'r2' } }, { status: 201 });
      }),
    );

    renderDetail(manager);
    await waitFor(() => expect(screen.getByText('暂无版本')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '创建版本' }));

    await waitFor(() => expect(screen.getByText('历史')).toBeDefined());
  });

  it('渠道未绑定时阻止发布并提示必填项', async () => {
    server.use(
      http.get('*/api/v1/agents/a1', () =>
        HttpResponse.json({ data: agent(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agents/a1/versions', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
    );

    renderDetail(manager);

    await waitFor(() =>
      expect(screen.getByRole('button', { name: '补齐必填项' })).toBeDefined(),
    );
    expect((screen.getByRole('button', { name: '补齐必填项' }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText('至少绑定一个渠道')).toBeDefined();
  });

  it('必填项满足且无待发布版本时主操作是创建版本', async () => {
    server.use(
      http.get('*/api/v1/agents/a1', () =>
        HttpResponse.json({ data: agent(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agents/a1/versions', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/channels', () =>
        HttpResponse.json({
          data: {
            mapping: null,
            channels: [
              { id: 'c1', workspaceId: 'w1', inboxId: 'i1', status: 'active', defaultAgentId: 'a1' },
            ],
          },
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderDetail(manager);

    await waitFor(() =>
      expect(screen.getByRole('button', { name: '创建版本' })).toBeDefined(),
    );
  });

  it('有未保存修改时离开页面需要确认', async () => {
    server.use(
      http.get('*/api/v1/agents/a1', () =>
        HttpResponse.json({ data: agent(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agents/a1/versions', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
    );

    renderDetail(manager);
    await waitFor(() => expect(screen.getByLabelText('Agent 指令')).toBeDefined());
    await userEvent.type(screen.getByLabelText('Agent 指令'), '，补充');

    await userEvent.click(screen.getByRole('link', { name: '返回 Agent 列表' }));

    await waitFor(() =>
      expect(screen.getByText('离开当前页面？')).toBeDefined(),
    );
    await userEvent.click(screen.getByRole('button', { name: '取消' }));
    expect(screen.queryByText('离开当前页面？')).toBeNull();
  });

  it('发布需要确认，取消不发请求', async () => {
    let publishCalls = 0;
    server.use(
      http.get('*/api/v1/agents/a1', () =>
        HttpResponse.json({ data: agent(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agents/a1/versions', () =>
        HttpResponse.json({
          data: [
            {
              id: 'v1',
              agentId: 'a1',
              versionNo: 1,
              snapshot: agent().draftSnapshot,
              checksum: 'sha256:v1',
              createdAt: '2026-11-30T10:00:00Z',
              active: false,
            },
          ],
          meta: { request_id: 'r' },
        }),
      ),
      http.post('*/api/v1/agents/a1/publish', () => {
        publishCalls += 1;
        return HttpResponse.json({ data: { agent: agent(), version: {} }, meta: { request_id: 'r2' } });
      }),
    );

    renderDetail(manager);
    await waitFor(() => expect(screen.getByRole('button', { name: '发布' })).toBeDefined());

    fireEvent.click(screen.getByRole('button', { name: '发布' }));
    await waitFor(() => expect(screen.getByRole('dialog')).toBeDefined());
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: '取消' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(publishCalls).toBe(0);
  });

  it('归档需要确认', async () => {
    let archived = false;
    server.use(
      http.get('*/api/v1/agents/a1', () =>
        HttpResponse.json({ data: agent(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agents/a1/versions', () =>
        HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
      ),
      http.patch('*/api/v1/agents/a1', async ({ request }) => {
        const body = (await request.json()) as { status?: string };
        archived = body.status === 'archived';
        return HttpResponse.json({ data: agent({ status: 'archived' }), meta: { request_id: 'r2' } });
      }),
    );

    renderDetail(manager);
    await waitFor(() => expect(screen.getByRole('button', { name: '归档 Agent' })).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '归档 Agent' }));
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: '归档' }));

    await waitFor(() => expect(archived).toBe(true));
  });

  it('只读用户看不到保存、归档与版本操作', async () => {
    server.use(
      http.get('*/api/v1/agents/a1', () =>
        HttpResponse.json({ data: agent(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agents/a1/versions', () =>
        HttpResponse.json({
          data: [
            {
              id: 'v1',
              agentId: 'a1',
              versionNo: 1,
              snapshot: agent().draftSnapshot,
              checksum: 'sha256:v1',
              createdAt: '2026-11-30T10:00:00Z',
              active: false,
            },
          ],
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderDetail(reader);
    await waitFor(() => expect(screen.getByText('历史')).toBeDefined());

    expect(screen.queryByRole('button', { name: '保存草稿' })).toBeNull();
    expect(screen.queryByRole('button', { name: '归档 Agent' })).toBeNull();
    expect(screen.queryByRole('button', { name: '创建版本' })).toBeNull();
    expect(screen.queryByRole('button', { name: '发布' })).toBeNull();
  });
});
