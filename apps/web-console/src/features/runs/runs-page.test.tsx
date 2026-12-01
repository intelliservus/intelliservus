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
import { RunDetailPage } from '@/features/runs/run-detail-page';
import { RunsPage } from '@/features/runs/runs-page';
import { ScopeTestProvider, createScope } from '@/test/scope';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const manager: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '运行管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['run:read', 'run:cancel'],
};

const reader: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '只读用户' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['run:read'],
};

function errorEnvelope(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 't1' },
  };
}

function run(overrides: Record<string, unknown> = {}) {
  return {
    id: 'r1',
    workspaceId: 'w1',
    conversationId: 'c1',
    inputMessageId: 'm1',
    agentId: 'a1',
    agentVersionId: 'v1',
    state: 'running',
    outputDraft: '建议回复',
    errorCode: null,
    model: 'fake-model',
    inputTokens: 10,
    outputTokens: 20,
    traceId: 'trace-1',
    ...overrides,
  };
}

function trace(overrides: Record<string, unknown> = {}) {
  return {
    runId: 'r1',
    traceId: 'trace-1',
    webhook: { deliveryId: 'd1', eventType: 'message_created' },
    message: { id: 'm1', externalId: 'ext-1' },
    processing: [{ id: 'p1', type: 'agent_run', status: 'completed' }],
    conversation: { id: 'c1', stateVersion: 3, aiStatus: 'ai_replied' },
    run: { state: 'running', model: 'fake-model' },
    modelCalls: [{ id: 1, provider: 'anthropic', quantity: 10 }],
    retrieval: { citations: [] },
    tools: [{ id: 'e1', state: 'SUCCEEDED' }],
    delivery: null,
    ...overrides,
  };
}

function renderAt(session: SessionState, path = '/runs/r1') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={createApiClient()}>
        <SessionProvider value={session}>
          <MemoryRouter initialEntries={[path]}>
            <ScopeTestProvider value={createScope({ workspaceId: 'w1' })}>
              <Routes>
                <Route path="/runs" element={<RunsPage />} />
                <Route path="/runs/:runId" element={<RunDetailPage />} />
              </Routes>
            </ScopeTestProvider>
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

describe('运行页面', () => {
  it('从查询页跳到 Run 详情', async () => {
    server.use(
      http.get('*/api/v1/agent-runs/r1', () =>
        HttpResponse.json({ data: run(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agent-runs/r1/trace', () =>
        HttpResponse.json({ data: trace(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/agent-runs', () =>
        HttpResponse.json({
          data: { items: [run()], next_cursor: null },
          meta: { request_id: 'r' },
        }),
      ),
      http.get('*/api/v1/workspaces/w1/agents', () =>
        HttpResponse.json({ data: [{ id: 'a1', name: 'Agent A' }], meta: { request_id: 'r' } }),
      ),
    );

    renderAt(manager, '/runs');

    await userEvent.type(screen.getByLabelText('Run ID'), 'r1');
    await userEvent.click(screen.getByRole('button', { name: '查看运行' }));

    await waitFor(() => expect(screen.getByText('运行详情')).toBeDefined());
    expect(screen.getAllByText('fake-model').length).toBeGreaterThan(0);
  });

  it('展示 Trace 分段与缺失段', async () => {
    server.use(
      http.get('*/api/v1/agent-runs/r1', () =>
        HttpResponse.json({ data: run(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agent-runs/r1/trace', () =>
        HttpResponse.json({ data: trace(), meta: { request_id: 'r' } }),
      ),
    );

    renderAt(manager);

    await waitFor(() => expect(screen.getByText('Webhook')).toBeDefined());
    expect(screen.getByText('消息')).toBeDefined();
    expect(screen.getByText('模型调用')).toBeDefined();
    expect(screen.getByText('工具执行')).toBeDefined();
    expect(screen.getByText('发送')).toBeDefined();
    expect(screen.getAllByText('无记录').length).toBeGreaterThan(0);
  });

  it('取消需要确认，取消不发请求', async () => {
    let cancelCalls = 0;
    server.use(
      http.get('*/api/v1/agent-runs/r1', () =>
        HttpResponse.json({ data: run(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agent-runs/r1/trace', () =>
        HttpResponse.json({ data: trace(), meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/agent-runs/r1/cancel', () => {
        cancelCalls += 1;
        return new HttpResponse(null, { status: 204 });
      }),
    );

    renderAt(manager);
    await waitFor(() => expect(screen.getByRole('button', { name: '取消运行' })).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '取消运行' }));
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: '取消' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(cancelCalls).toBe(0);
  });

  it('确认取消后刷新状态并隐藏入口', async () => {
    let state = 'running';
    server.use(
      http.get('*/api/v1/agent-runs/r1', () =>
        HttpResponse.json({ data: run({ state }), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agent-runs/r1/trace', () =>
        HttpResponse.json({ data: trace(), meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/agent-runs/r1/cancel', () => {
        state = 'cancelled';
        return new HttpResponse(null, { status: 204 });
      }),
    );

    renderAt(manager);
    await waitFor(() => expect(screen.getByRole('button', { name: '取消运行' })).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '取消运行' }));
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: '取消运行' }));

    await waitFor(() => expect(screen.getByText('已取消')).toBeDefined());
    expect(screen.queryByRole('button', { name: '取消运行' })).toBeNull();
  });

  it('终态 Run 不显示取消入口', async () => {
    server.use(
      http.get('*/api/v1/agent-runs/r1', () =>
        HttpResponse.json({ data: run({ state: 'succeeded' }), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agent-runs/r1/trace', () =>
        HttpResponse.json({ data: trace(), meta: { request_id: 'r' } }),
      ),
    );

    renderAt(manager);
    await waitFor(() => expect(screen.getByText('成功')).toBeDefined());

    expect(screen.queryByRole('button', { name: '取消运行' })).toBeNull();
  });

  it('缺少 run:cancel 时不显示取消入口', async () => {
    server.use(
      http.get('*/api/v1/agent-runs/r1', () =>
        HttpResponse.json({ data: run(), meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/agent-runs/r1/trace', () =>
        HttpResponse.json({ data: trace(), meta: { request_id: 'r' } }),
      ),
    );

    renderAt(reader);
    await waitFor(() => expect(screen.getAllByText('running').length).toBeGreaterThan(0));

    expect(screen.queryByRole('button', { name: '取消运行' })).toBeNull();
  });

  it('Run 不存在显示错误', async () => {
    server.use(
      http.get('*/api/v1/agent-runs/missing', () =>
        HttpResponse.json(errorEnvelope('RESOURCE_NOT_FOUND'), { status: 404 }),
      ),
      http.get('*/api/v1/agent-runs/missing/trace', () =>
        HttpResponse.json(errorEnvelope('RESOURCE_NOT_FOUND'), { status: 404 }),
      ),
    );

    renderAt(manager, '/runs/missing');

    await waitFor(() =>
      expect(screen.getByRole('alert').textContent).toContain('测试错误'),
    );
  });
});
