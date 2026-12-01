import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { SessionProvider, type SessionState } from '@/app/session';
import type { ScopeState } from '@/app/scope';
import { OverviewPage } from '@/features/overview/overview-page';
import { ScopeTestProvider, createScope } from '@/test/scope';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const platformAdmin: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '平台管理员' },
  scope: 'platform',
  tenantId: null,
  permissions: ['overview:read'],
};

const tenantAdmin: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '租户管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['overview:read'],
};

const platformScope: ScopeState = createScope({
  isPlatform: true,
  tenantId: 't1',
  tenantName: '租户 A',
  workspaceId: 'w1',
  workspaceName: '空间 A',
});

function ok(data: unknown) {
  return HttpResponse.json({ data, meta: { request_id: 'r' } });
}

function dashboardHandlers({ channels = true }: { channels?: boolean } = {}) {
  return [
    ...(channels
      ? [
          http.get('*/api/v1/workspaces/w1/channels', () =>
            ok({ mapping: null, channels: [{ id: 'ch1' }, { id: 'ch2' }] }),
          ),
        ]
      : []),
    http.get('*/api/v1/workspaces/w1/agents', () =>
      ok([{ id: 'a1' }, { id: 'a2' }, { id: 'a3' }]),
    ),
    http.get('*/api/v1/workspaces/w1/knowledge-bases', () => ok([{ id: 'kb1' }])),
    http.get('*/api/v1/workspaces/w1/tools', () =>
      ok([{ id: 'tl1' }, { id: 'tl2' }, { id: 'tl3' }, { id: 'tl4' }]),
    ),
    http.get('*/api/v1/workspaces/w1/handoffs', () =>
      ok(
        [1, 2, 3, 4, 5].map((n) => ({ id: `h${n}`, status: 'pending' })),
      ),
    ),
    http.get('*/api/v1/workspaces/w1/reply-drafts', () =>
      ok({
        items: [
          { id: 'd1', state: 'pending', content: '建议一' },
          { id: 'd2', state: 'pending', content: '建议二' },
        ],
        next_cursor: null,
      }),
    ),
    http.get('*/api/v1/workspaces/w1/offline-messages', () =>
      ok([{ id: 'o1' }, { id: 'o2' }, { id: 'o3' }, { id: 'o4' }, { id: 'o5' }, { id: 'o6' }]),
    ),
    http.get('*/api/v1/workspaces/w1/tool-approvals', () =>
      ok([1, 2, 3, 4, 5, 6, 7].map((n) => ({ id: `p${n}`, state: 'pending' }))),
    ),
    http.get('*/api/v1/workspaces/w1/agent-runs', ({ request }) => {
      const state = new URL(request.url).searchParams.get('state');
      if (state === 'failed') {
        return ok({
          items: [
            { id: 'run-f', state: 'failed', agentId: 'a1', createdAt: '2026-12-01T07:00:00Z' },
          ],
          next_cursor: null,
        });
      }
      return ok({
        items: [
          { id: 'run-1', state: 'succeeded', agentId: 'a1', createdAt: '2026-12-01T09:00:00Z' },
          { id: 'run-2', state: 'running', agentId: 'a2', createdAt: '2026-12-01T08:00:00Z' },
        ],
        next_cursor: null,
      });
    }),
  ];
}

function renderOverview(session: SessionState, scope: ScopeState = createScope()) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={createApiClient()}>
        <SessionProvider value={session}>
          <MemoryRouter initialEntries={['/overview']}>
            <ScopeTestProvider value={scope}>
              <Routes>
                <Route path="/overview" element={<OverviewPage />} />
                <Route path="/channels" element={<div>渠道页面</div>} />
              </Routes>
            </ScopeTestProvider>
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

describe('工作台页面', () => {
  it('平台管理员看到租户/工作空间数量、资源与最近运行', async () => {
    server.use(...dashboardHandlers());

    renderOverview(platformAdmin, platformScope);

    expect(screen.getByTestId('metric-租户数').textContent).toBe('1');
    expect(screen.getByTestId('metric-当前租户工作空间数').textContent).toBe('1');

    await waitFor(() =>
      expect(screen.getByTestId('metric-渠道').textContent).toBe('2'),
    );
    expect(screen.getByTestId('metric-AI 智能体').textContent).toBe('3');
    expect(screen.getByTestId('metric-知识库').textContent).toBe('1');
    expect(screen.getByTestId('metric-工具').textContent).toBe('4');
    expect(screen.getByTestId('attention-待接管').textContent).toBe('5');
    expect(screen.getByTestId('attention-待确认草稿').textContent).toBe('2');
    expect(screen.getByTestId('attention-待审批工具').textContent).toBe('7');
    expect(screen.getByTestId('attention-离线留言').textContent).toBe('6');
    expect(screen.getByTestId('attention-失败 Run').textContent).toBe('1');
    expect(screen.getByRole('heading', { name: '今日待办' })).toBeDefined();
    expect(screen.getByRole('heading', { name: 'AI 运行' })).toBeDefined();
    expect(screen.getByRole('heading', { name: '资源' })).toBeDefined();

    const runLink = screen.getAllByRole('link', { name: '查看' })[0]!;
    expect(runLink.getAttribute('href')).toBe('/runs/run-1');
    expect(screen.getByText('运营指标（解决率、用量、成本）将在 M6 交付，当前暂未启用。')).toBeDefined();

    expect(screen.queryByRole('link', { name: '渠道' })).toBeNull();
  });

  it('租户管理员使用全局范围查看工作空间概览', async () => {
    server.use(...dashboardHandlers());

    renderOverview(tenantAdmin);

    await waitFor(() =>
      expect(screen.getByTestId('metric-渠道').textContent).toBe('2'),
    );
    expect(screen.queryByTestId('metric-租户数')).toBeNull();
  });

  it('未选择工作空间时展示选择提示且不查询业务数据', () => {
    renderOverview(tenantAdmin, createScope({ workspaceId: null, workspaceName: null }));

    expect(screen.getByText('尚未选择工作空间')).toBeDefined();
    expect(screen.queryByTestId('metric-渠道')).toBeNull();
  });

  it('指标加载失败时展示重试入口', async () => {
    let attempts = 0;
    server.use(
      http.get('*/api/v1/workspaces/w1/channels', () => {
        attempts += 1;
        return HttpResponse.json(
          {
            error: {
              code: 'INTERNAL_ERROR',
              message: '测试错误',
              details: {},
              retryable: true,
              trace_id: 't1',
            },
          },
          { status: 500 },
        );
      }),
      ...dashboardHandlers({ channels: false }),
    );

    renderOverview(tenantAdmin);

    await waitFor(() =>
      expect(screen.getByTestId('metric-渠道').textContent).toBe('—'),
    );
    expect(screen.getByRole('alert')).toBeDefined();

    await userEvent.click(screen.getAllByRole('button', { name: '重试' })[0]!);
    await waitFor(() => expect(attempts).toBe(2));
  });
});
