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
import { ChannelsPage } from '@/features/channels/channels-page';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
beforeEach(() => {
  server.use(
    http.get('*/api/v1/workspaces/w1/agents', () =>
      HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
    ),
  );
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const manager: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '渠道管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['channel:read', 'channel:manage'],
};

const reader: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '只读用户' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['channel:read'],
};

function errorEnvelope(code: string, details: Record<string, unknown> = {}) {
  return {
    error: { code, message: '测试错误', details, retryable: false, trace_id: 't1' },
  };
}

function renderChannels(session: SessionState) {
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
            <ChannelsPage />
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

const channel = {
  id: 'c1',
  workspaceId: 'w1',
  inboxId: 'inbox-1',
  displayName: '售后渠道',
  status: 'active',
  defaultAgentId: null,
};

describe('渠道页面', () => {
  it('展示映射状态与渠道列表', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/channels', () =>
        HttpResponse.json({
          data: {
            mapping: {
              id: 'm1',
              workspaceId: 'w1',
              accountId: '1',
              status: 'active',
              provisioningStep: 'done',
            },
            channels: [channel],
          },
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderChannels(manager);
    await selectWorkspace();

    await waitFor(() => expect(screen.getByText('售后渠道')).toBeDefined());
    expect(screen.getAllByText(/Chatwoot 映射/).length).toBeGreaterThan(0);
    expect(screen.getByText(/状态：active/)).toBeDefined();
  });

  it('没有映射时显示未开通提示', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/channels', () =>
        HttpResponse.json({
          data: { mapping: null, channels: [] },
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderChannels(manager);
    await selectWorkspace();

    await waitFor(() => expect(screen.getByText('尚未开通 Chatwoot Account 映射。')).toBeDefined());
    expect(screen.getByText('暂无渠道')).toBeDefined();
  });

  it('渠道加载失败显示可重试错误', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/channels', () =>
        HttpResponse.json(errorEnvelope('SYS_INTERNAL'), { status: 500 }),
      ),
    );

    renderChannels(manager);
    await selectWorkspace();

    const alert = await screen.findByRole('alert');
    expect(within(alert).getByRole('button', { name: '重试' })).toBeDefined();
  });

  it('登记已有渠道后列表出现新渠道', async () => {
    let list = [channel];
    server.use(
      http.get('*/api/v1/workspaces/w1/channels', () =>
        HttpResponse.json({
          data: { mapping: null, channels: list },
          meta: { request_id: 'r' },
        }),
      ),
      http.post('*/api/v1/workspaces/w1/channels', async ({ request }) => {
        const body = (await request.json()) as {
          mode: string;
          account_id: string;
          inbox_id: string;
          display_name?: string;
        };
        const created = {
          id: 'c2',
          workspaceId: 'w1',
          inboxId: body.inbox_id,
          displayName: body.display_name ?? '新渠道',
          status: 'active',
          defaultAgentId: null,
        };
        list = [...list, created];
        return HttpResponse.json(
          { data: { mapping: null, channels: list }, meta: { request_id: 'r2' } },
          { status: 201 },
        );
      }),
    );

    renderChannels(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('售后渠道')).toBeDefined());

    await userEvent.type(screen.getByLabelText('Account ID'), '2');
    await userEvent.type(screen.getByLabelText('Inbox ID'), 'inbox-2');
    await userEvent.type(screen.getByLabelText('新渠道显示名称（可选）'), '新渠道');
    await userEvent.click(screen.getByRole('button', { name: '添加渠道' }));

    await waitFor(() => expect(screen.getByText('新渠道')).toBeDefined());
  });

  it('自动开通依赖不可用时显示错误', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/channels', () =>
        HttpResponse.json({
          data: { mapping: null, channels: [] },
          meta: { request_id: 'r' },
        }),
      ),
      http.post('*/api/v1/workspaces/w1/channels', () =>
        HttpResponse.json(errorEnvelope('SYS_DEPENDENCY_UNAVAILABLE'), { status: 503 }),
      ),
    );

    renderChannels(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('暂无渠道')).toBeDefined());

    await userEvent.selectOptions(screen.getByLabelText('方式'), 'provision');
    await userEvent.type(screen.getByLabelText('Inbox 名称'), 'support');
    await userEvent.click(screen.getByRole('button', { name: '添加渠道' }));

    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('测试错误'));
  });

  it('编辑渠道显示名、状态并绑定已发布 Agent', async () => {
    let patched: Record<string, unknown> | null = null;
    server.use(
      http.get('*/api/v1/workspaces/w1/agents', () =>
        HttpResponse.json({
          data: [
            { id: 'a1', workspaceId: 'w1', name: 'Agent A', status: 'active', activeVersionId: 'v1', draftSnapshot: {} },
            { id: 'a2', workspaceId: 'w1', name: 'Agent B', status: 'active', activeVersionId: null, draftSnapshot: {} },
          ],
          meta: { request_id: 'r' },
        }),
      ),
      http.get('*/api/v1/workspaces/w1/channels', () =>
        HttpResponse.json({
          data: { mapping: null, channels: [channel] },
          meta: { request_id: 'r' },
        }),
      ),
      http.patch('*/api/v1/channels/c1', async ({ request }) => {
        patched = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ data: channel, meta: { request_id: 'r2' } });
      }),
    );

    renderChannels(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('售后渠道')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '编辑' }));
    await userEvent.clear(screen.getByLabelText('渠道显示名称'));
    await userEvent.type(screen.getByLabelText('渠道显示名称'), '新名称');
    expect((screen.getByLabelText('渠道显示名称') as HTMLInputElement).value).toBe('新名称');
    await userEvent.selectOptions(screen.getByLabelText('默认 Agent'), 'a1');
    await userEvent.click(screen.getByRole('button', { name: '保存' }));

    await waitFor(() => expect(patched).not.toBeNull());
    expect(patched).toMatchObject({
      display_name: '新名称',
      default_agent_id: 'a1',
    });
    expect(screen.queryByRole('option', { name: 'Agent B' })).toBeNull();
  });

  it('只读用户看不到添加与编辑入口', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/channels', () =>
        HttpResponse.json({
          data: { mapping: null, channels: [channel] },
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderChannels(reader);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('售后渠道')).toBeDefined());

    expect(screen.queryByRole('button', { name: '添加渠道' })).toBeNull();
    expect(screen.queryByRole('button', { name: '编辑' })).toBeNull();
  });
});
