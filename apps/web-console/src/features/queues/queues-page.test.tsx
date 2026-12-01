import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { SessionProvider, type SessionState } from '@/app/session';
import { QueuesPage } from '@/features/queues/queues-page';
import { chatwootConversationUrl } from '@/features/queues/chatwoot-link';
import { ScopeTestProvider, createScope } from '@/test/scope';

const server = setupServer();
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => {
  server.resetHandlers();
  vi.unstubAllEnvs();
});
afterAll(() => server.close());

const session: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '客服主管' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['handoff:read', 'handoff:manage', 'run:read', 'run:confirm', 'tool:approve'],
};

function ok(data: unknown) {
  return HttpResponse.json({ data, meta: { request_id: 'r' } });
}

const handoffs = [
  {
    id: 'h1',
    conversationId: 'c1',
    reason: '客户要求人工',
    status: 'pending',
    attempts: 1,
  },
  {
    id: 'h2',
    conversationId: 'c2',
    reason: '已同步',
    status: 'synced',
    attempts: 1,
  },
];

const drafts = [
  {
    id: 'd1',
    agentRunId: 'r1',
    conversationId: 'c1',
    content: '建议回复一',
    state: 'pending',
    sourceAutonomy: 'A1',
    createdAt: '2026-12-01T10:00:00Z',
    expiresAt: '2026-12-01T10:30:00Z',
  },
  {
    id: 'd2',
    agentRunId: 'r2',
    conversationId: 'c2',
    content: '建议回复二',
    state: 'pending',
    sourceAutonomy: 'A1',
    createdAt: '2026-12-01T11:00:00Z',
    expiresAt: '2026-12-01T11:30:00Z',
  },
];

const offline = [
  {
    id: 'o1',
    conversationId: 'c1',
    content: '请回电',
    status: 'pending',
    createdAt: '2026-12-01T09:00:00Z',
  },
];

const approvals = [
  {
    id: 'a1',
    executionId: 'e1',
    riskLevel: 'R2',
    state: 'pending',
    requestedAt: '2026-12-01T09:00:00Z',
  },
];

const failedRuns = [
  {
    id: 'run-1',
    agentId: 'agent-1',
    state: 'failed',
    errorCode: 'MODEL_UNAVAILABLE',
    createdAt: '2026-12-01T08:00:00Z',
  },
];

function baseHandlers() {
  return [
    http.get('*/api/v1/workspaces/w1/handoffs', () => ok(handoffs)),
    http.get('*/api/v1/workspaces/w1/reply-drafts', () =>
      ok({ items: drafts, next_cursor: null }),
    ),
    http.get('*/api/v1/workspaces/w1/offline-messages', () => ok(offline)),
    http.get('*/api/v1/workspaces/w1/tool-approvals', () => ok(approvals)),
    http.get('*/api/v1/workspaces/w1/agent-runs', () =>
      ok({ items: failedRuns, next_cursor: null }),
    ),
    http.get('*/api/v1/workspaces/w1/channels', () =>
      ok({ mapping: { id: 'm1', workspaceId: 'w1', accountId: '1', status: 'active', provisioningStep: 'done' }, channels: [] }),
    ),
  ];
}

function renderQueues() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={createApiClient()}>
        <SessionProvider value={session}>
          <MemoryRouter initialEntries={['/queues']}>
            <ScopeTestProvider value={createScope({ workspaceId: 'w1' })}>
              <QueuesPage />
            </ScopeTestProvider>
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

describe('待办中心', () => {
  it('按分类展示待办数量并默认显示接管', async () => {
    server.use(...baseHandlers());
    renderQueues();

    await waitFor(() =>
      expect(screen.getAllByText('客户要求人工').length).toBeGreaterThan(0),
    );
    expect(screen.getByRole('tab', { name: /接管/ }).textContent).toContain('1');
    expect(screen.getByRole('tab', { name: /A1 草稿/ }).textContent).toContain('2');
    expect(screen.getByRole('tab', { name: /离线留言/ }).textContent).toContain('1');
    expect(screen.getByRole('tab', { name: /工具审批/ }).textContent).toContain('1');
    expect(screen.getByRole('tab', { name: /失败 Run/ }).textContent).toContain('1');
    expect(screen.queryByText('已同步')).toBeNull();
  });

  it('确认 A1 草稿并提交修改内容', async () => {
    let confirmed: { content?: string } | null = null;
    server.use(
      ...baseHandlers(),
      http.post('*/api/v1/drafts/d1/confirm', async ({ request }) => {
        confirmed = (await request.json()) as { content?: string };
        return ok({ ...drafts[0], state: 'sent' });
      }),
    );
    renderQueues();

    await userEvent.click(screen.getByRole('tab', { name: /A1 草稿/ }));
    await waitFor(() => expect(screen.getByLabelText('草稿内容')).toBeDefined());
    await userEvent.clear(screen.getByLabelText('草稿内容'));
    await userEvent.type(screen.getByLabelText('草稿内容'), '修改后的回复');
    await userEvent.click(screen.getByRole('button', { name: '确认发送' }));

    await waitFor(() => expect(confirmed).toEqual({ content: '修改后的回复' }));
  });

  it('批准工具执行', async () => {
    let approved = false;
    server.use(
      ...baseHandlers(),
      http.post('*/api/v1/tools/executions/e1/approve', () => {
        approved = true;
        return ok({ executionId: 'e1', state: 'SUCCEEDED', result: {} });
      }),
    );
    renderQueues();

    await userEvent.click(screen.getByRole('tab', { name: /工具审批/ }));
    await waitFor(() =>
      expect(screen.getByRole('button', { name: '批准执行' })).toBeDefined(),
    );
    await userEvent.click(screen.getByRole('button', { name: '批准执行' }));

    await waitFor(() => expect(approved).toBe(true));
  });

  it('空队列显示空态', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/handoffs', () => ok([])),
      http.get('*/api/v1/workspaces/w1/reply-drafts', () =>
        ok({ items: [], next_cursor: null }),
      ),
      http.get('*/api/v1/workspaces/w1/offline-messages', () => ok([])),
      http.get('*/api/v1/workspaces/w1/tool-approvals', () => ok([])),
      http.get('*/api/v1/workspaces/w1/agent-runs', () =>
        ok({ items: [], next_cursor: null }),
      ),
      http.get('*/api/v1/workspaces/w1/channels', () =>
        ok({ mapping: null, channels: [] }),
      ),
    );
    renderQueues();

    await waitFor(() => expect(screen.getByText('当前没有待处理项。')).toBeDefined());
  });
});

describe('Chatwoot 深链', () => {
  it('缺少基础地址时返回空', () => {
    vi.stubEnv('VITE_CHATWOOT_BASE_URL', '');
    expect(chatwootConversationUrl('1', 'c1')).toBeNull();
  });

  it('拼接账号与会话链接', () => {
    vi.stubEnv('VITE_CHATWOOT_BASE_URL', 'https://chat.example.com/');
    expect(chatwootConversationUrl('1', 'c1')).toBe(
      'https://chat.example.com/app/accounts/1/conversations/c1',
    );
  });
});
