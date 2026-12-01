import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { SessionProvider, type SessionState } from '@/app/session';
import { CollaborationPage } from '@/features/collaboration/collaboration-page';

const server = setupServer();

function settings() {
  return {
    workspaceId: 'w1',
    timezone: 'UTC',
    weeklyHours: {},
    holidays: [],
    offlineMessage: '',
    expectedReply: '',
    manualOffline: false,
    recoveryStrategy: 'resume_ai',
    chatwootTeamId: null,
    chatwootAssigneeId: null,
  };
}

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
beforeEach(() => {
  server.use(
    http.get('*/api/v1/workspaces', () =>
      HttpResponse.json({
        data: [{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }],
        meta: { request_id: 'r' },
      }),
    ),
    http.get('*/api/v1/workspaces/w1/handoffs', () =>
      HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
    ),
    http.get('*/api/v1/workspaces/w1/handoff-settings', () =>
      HttpResponse.json({ data: settings(), meta: { request_id: 'r' } }),
    ),
    http.get('*/api/v1/workspaces/w1/offline-messages', () =>
      HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
    ),
    http.get('*/api/v1/workspaces/w1/tool-approvals', () =>
      HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
    ),
  );
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const manager: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '协作管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['handoff:read', 'handoff:manage', 'run:confirm', 'tool:approve'],
};

const reader: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '只读用户' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['handoff:read'],
};

function errorEnvelope(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 't1' },
  };
}

const handoff = {
  id: 'h1',
  conversationId: 'c1',
  reason: 'customer_request',
  status: 'synced',
  requestedByType: 'user',
  attempts: 1,
  lastError: null,
  createdAt: '2026-11-30T10:00:00Z',
};

const offline = {
  id: 'o1',
  conversationId: 'c1',
  content: '请回电',
  contactInfo: {},
  status: 'pending',
  claimedBy: null,
  createdAt: '2026-11-30T10:00:00Z',
  expiresAt: '2026-12-30T10:00:00Z',
};

const draft = {
  id: 'd1',
  agentRunId: 'r1',
  conversationId: 'c1',
  content: '建议回复',
  confirmedContent: null,
  state: 'pending',
  sourceAutonomy: 'A1',
  createdAt: '2026-11-30T10:00:00Z',
  expiresAt: '2026-11-30T10:30:00Z',
};

const approval = {
  id: 'ap1',
  executionId: 'e1',
  riskLevel: 'R2',
  state: 'pending',
  requestedAt: '2026-11-30T10:00:00Z',
  expiresAt: '2026-11-30T10:30:00Z',
};

function renderCollaboration(session: SessionState) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={createApiClient()}>
        <SessionProvider value={session}>
          <MemoryRouter>
            <CollaborationPage />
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

describe('协作页面', () => {
  it('展示接管、离线留言、待审批与设置', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/handoffs', () =>
        HttpResponse.json({ data: [handoff], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/offline-messages', () =>
        HttpResponse.json({ data: [offline], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/tool-approvals', () =>
        HttpResponse.json({ data: [approval], meta: { request_id: 'r' } }),
      ),
    );

    renderCollaboration(manager);
    await selectWorkspace();

    await waitFor(() => expect(screen.getByText('customer_request')).toBeDefined());
    expect(screen.getByText('请回电')).toBeDefined();
    expect(screen.getByText('e1')).toBeDefined();
    expect(screen.getByDisplayValue('UTC')).toBeDefined();
  });

  it('按会话查询草稿，修改后确认发送', async () => {
    let drafts: Record<string, unknown>[] = [draft];
    let confirmedContent: string | null = null;
    server.use(
      http.get('*/api/v1/conversations/c1/drafts', () =>
        HttpResponse.json({ data: drafts, meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/drafts/d1/confirm', async ({ request }) => {
        const body = (await request.json()) as { content?: string | null };
        confirmedContent = body.content ?? null;
        drafts = [{ ...draft, state: 'sent', confirmedContent: body.content ?? draft.content }];
        return HttpResponse.json({ data: drafts[0], meta: { request_id: 'r2' } });
      }),
    );

    renderCollaboration(manager);
    await selectWorkspace();
    await userEvent.type(screen.getByLabelText('会话 ID', { exact: true }), 'c1');
    await userEvent.click(screen.getByRole('button', { name: '查询草稿' }));

    await waitFor(() => expect(screen.getByLabelText('草稿内容 d1')).toBeDefined());
    await userEvent.clear(screen.getByLabelText('草稿内容 d1'));
    await userEvent.type(screen.getByLabelText('草稿内容 d1'), '修改后的回复');
    await userEvent.click(screen.getByRole('button', { name: '确认发送' }));

    await waitFor(() => expect(confirmedContent).toBe('修改后的回复'));
    await waitFor(() => expect(screen.getByText('sent')).toBeDefined());
  });

  it('填写原因拒绝草稿', async () => {
    let reason: string | null = null;
    server.use(
      http.get('*/api/v1/conversations/c1/drafts', () =>
        HttpResponse.json({ data: [draft], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/drafts/d1/reject', async ({ request }) => {
        const body = (await request.json()) as { reason: string };
        reason = body.reason;
        return HttpResponse.json({
          data: { ...draft, state: 'rejected', reason: body.reason },
          meta: { request_id: 'r2' },
        });
      }),
    );

    renderCollaboration(manager);
    await selectWorkspace();
    await userEvent.type(screen.getByLabelText('会话 ID', { exact: true }), 'c1');
    await userEvent.click(screen.getByRole('button', { name: '查询草稿' }));
    await waitFor(() => expect(screen.getByLabelText('拒绝原因 d1')).toBeDefined());

    await userEvent.type(screen.getByLabelText('拒绝原因 d1'), '语气不合适');
    await userEvent.click(screen.getByRole('button', { name: '拒绝草稿' }));

    await waitFor(() => expect(reason).toBe('语气不合适'));
  });

  it('保存接管设置', async () => {
    let body: Record<string, unknown> | null = null;
    server.use(
      http.put('*/api/v1/workspaces/w1/handoff-settings', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ data: settings(), meta: { request_id: 'r2' } });
      }),
    );

    renderCollaboration(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByDisplayValue('UTC')).toBeDefined());

    await userEvent.clear(screen.getByLabelText('时区'));
    await userEvent.type(screen.getByLabelText('时区'), 'Asia/Shanghai');
    await userEvent.click(screen.getByLabelText('手动置为离线'));
    await userEvent.selectOptions(screen.getByLabelText('恢复策略'), 'stay_silent');
    await userEvent.type(screen.getByLabelText('离线留言提示'), '我们稍后回复');
    await userEvent.click(screen.getByRole('button', { name: '保存设置' }));

    await waitFor(() => expect(body).not.toBeNull());
    expect(body).toMatchObject({
      timezone: 'Asia/Shanghai',
      manual_offline: true,
      recovery_strategy: 'stay_silent',
      offline_message: '我们稍后回复',
    });
    await waitFor(() => expect(screen.getByText('接管设置已保存')).toBeDefined());
  });

  it('保存设置失败保留输入', async () => {
    server.use(
      http.put('*/api/v1/workspaces/w1/handoff-settings', () =>
        HttpResponse.json(errorEnvelope('PARAM_INVALID'), { status: 400 }),
      ),
    );

    renderCollaboration(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByDisplayValue('UTC')).toBeDefined());

    await userEvent.clear(screen.getByLabelText('时区'));
    await userEvent.type(screen.getByLabelText('时区'), 'Invalid/Zone');
    await userEvent.click(screen.getByRole('button', { name: '保存设置' }));

    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('测试错误'));
    expect(screen.getByDisplayValue('Invalid/Zone')).toBeDefined();
  });

  it('按状态过滤并认领/关闭离线留言', async () => {
    const statuses: Array<string | null> = [];
    const actions: string[] = [];
    server.use(
      http.get('*/api/v1/workspaces/w1/offline-messages', ({ request }) => {
        statuses.push(new URL(request.url).searchParams.get('status'));
        return HttpResponse.json({ data: [offline], meta: { request_id: 'r' } });
      }),
      http.post('*/api/v1/offline-messages/o1/claim', () => {
        actions.push('claim');
        return new HttpResponse(null, { status: 204 });
      }),
      http.post('*/api/v1/offline-messages/o1/close', () => {
        actions.push('close');
        return new HttpResponse(null, { status: 204 });
      }),
    );

    renderCollaboration(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('请回电')).toBeDefined());

    await userEvent.selectOptions(screen.getByLabelText('留言状态'), 'closed');
    await waitFor(() => expect(statuses).toContain('closed'));

    await userEvent.click(screen.getByRole('button', { name: '认领' }));
    await userEvent.click(screen.getByRole('button', { name: '关闭' }));
    await waitFor(() => expect(actions).toEqual(['claim', 'close']));
  });

  it('批准工具执行需要确认', async () => {
    let body: Record<string, unknown> | null = null;
    server.use(
      http.get('*/api/v1/workspaces/w1/tool-approvals', () =>
        HttpResponse.json({ data: [approval], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/tools/executions/e1/approve', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({
          data: { executionId: 'e1', state: 'SUCCEEDED', result: {} },
          meta: { request_id: 'r2' },
        });
      }),
    );

    renderCollaboration(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('e1')).toBeDefined());

    await userEvent.type(screen.getByLabelText('审批备注 e1'), '已核验');
    await userEvent.click(screen.getByRole('button', { name: '批准执行' }));
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: '批准' }));

    await waitFor(() => expect(body).toMatchObject({ note: '已核验' }));
  });

  it('拒绝审批填写原因，取消不发请求', async () => {
    let rejectCalls = 0;
    server.use(
      http.get('*/api/v1/workspaces/w1/tool-approvals', () =>
        HttpResponse.json({ data: [approval], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/tools/executions/e1/reject', () => {
        rejectCalls += 1;
        return HttpResponse.json({
          data: { executionId: 'e1', state: 'DENIED' },
          meta: { request_id: 'r2' },
        });
      }),
    );

    renderCollaboration(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('e1')).toBeDefined());

    await userEvent.type(screen.getByLabelText('审批备注 e1'), '风险过高');
    await userEvent.click(screen.getByRole('button', { name: '拒绝执行' }));
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: '取消' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(rejectCalls).toBe(0);
  });

  it('保存工作时间、节假日与 Chatwoot 映射', async () => {
    let body: Record<string, unknown> | null = null;
    server.use(
      http.put('*/api/v1/workspaces/w1/handoff-settings', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ data: settings(), meta: { request_id: 'r2' } });
      }),
    );

    renderCollaboration(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByDisplayValue('UTC')).toBeDefined());

    await userEvent.click(screen.getAllByRole('button', { name: '添加时段' })[0]!);
    fireEvent.change(screen.getByLabelText('周一 开始 1'), {
      target: { value: '08:30' },
    });
    fireEvent.change(screen.getByLabelText('节假日日期'), {
      target: { value: '2026-12-25' },
    });
    await userEvent.click(screen.getByRole('button', { name: '添加节假日' }));
    await userEvent.type(screen.getByLabelText('Chatwoot Team ID'), '7');
    await userEvent.type(screen.getByLabelText('Chatwoot Assignee ID'), '8');
    await userEvent.click(screen.getByRole('button', { name: '保存设置' }));

    await waitFor(() => expect(body).not.toBeNull());
    expect(body).toMatchObject({
      weekly_hours: { mon: [['08:30', '18:00']] },
      holidays: ['2026-12-25'],
      chatwoot_team_id: '7',
      chatwoot_assignee_id: '8',
    });
  });

  it('非法工作时间阻止提交', async () => {
    let putCalls = 0;
    server.use(
      http.put('*/api/v1/workspaces/w1/handoff-settings', () => {
        putCalls += 1;
        return HttpResponse.json({ data: settings(), meta: { request_id: 'r2' } });
      }),
    );

    renderCollaboration(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByDisplayValue('UTC')).toBeDefined());

    await userEvent.click(screen.getAllByRole('button', { name: '添加时段' })[0]!);
    fireEvent.change(screen.getByLabelText('周一 结束 1'), {
      target: { value: '08:00' },
    });
    await userEvent.click(screen.getByRole('button', { name: '保存设置' }));

    await waitFor(() =>
      expect(screen.getByRole('alert').textContent).toContain('开始必须早于结束'),
    );
    expect(putCalls).toBe(0);
  });

  it('手动创建接管', async () => {
    let body: Record<string, unknown> | null = null;
    server.use(
      http.post('*/api/v1/conversations/c1/handoff', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ data: handoff, meta: { request_id: 'r2' } }, { status: 201 });
      }),
    );

    renderCollaboration(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('手动创建接管')).toBeDefined());

    await userEvent.type(screen.getByLabelText('接管会话 ID'), 'c1');
    await userEvent.type(screen.getByLabelText('接管原因'), '客户要求');
    await userEvent.click(screen.getByRole('button', { name: '创建接管' }));

    await waitFor(() => expect(body).toMatchObject({ reason: '客户要求' }));
    await waitFor(() => expect(screen.getByText('接管已创建')).toBeDefined());
  });

  it('手动接管失败显示错误', async () => {
    server.use(
      http.post('*/api/v1/conversations/c1/handoff', () =>
        HttpResponse.json(errorEnvelope('RESOURCE_NOT_FOUND'), { status: 404 }),
      ),
    );

    renderCollaboration(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('手动创建接管')).toBeDefined());

    await userEvent.type(screen.getByLabelText('接管会话 ID'), 'c1');
    await userEvent.click(screen.getByRole('button', { name: '创建接管' }));

    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('测试错误'));
  });

  it('只读用户看不到写操作', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/handoffs', () =>
        HttpResponse.json({ data: [handoff], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/offline-messages', () =>
        HttpResponse.json({ data: [offline], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/workspaces/w1/tool-approvals', () =>
        HttpResponse.json({ data: [approval], meta: { request_id: 'r' } }),
      ),
    );

    renderCollaboration(reader);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('请回电')).toBeDefined());

    expect(screen.queryByRole('button', { name: '保存设置' })).toBeNull();
    expect(screen.queryByRole('button', { name: '认领' })).toBeNull();
    expect(screen.queryByRole('button', { name: '关闭' })).toBeNull();
    expect(screen.queryByRole('button', { name: '批准执行' })).toBeNull();
    expect(screen.queryByText('手动创建接管')).toBeNull();
    expect((screen.getByLabelText('时区') as HTMLInputElement).disabled).toBe(true);
  });
});
