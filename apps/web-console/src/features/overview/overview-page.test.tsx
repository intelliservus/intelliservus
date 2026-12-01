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
import { OverviewPage } from '@/features/overview/overview-page';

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
      ok([{ id: 'h1' }, { id: 'h2' }, { id: 'h3' }, { id: 'h4' }, { id: 'h5' }]),
    ),
    http.get('*/api/v1/workspaces/w1/offline-messages', () =>
      ok([{ id: 'o1' }, { id: 'o2' }, { id: 'o3' }, { id: 'o4' }, { id: 'o5' }, { id: 'o6' }]),
    ),
    http.get('*/api/v1/workspaces/w1/tool-approvals', () =>
      ok([
        { id: 'p1' },
        { id: 'p2' },
        { id: 'p3' },
        { id: 'p4' },
        { id: 'p5' },
        { id: 'p6' },
        { id: 'p7' },
      ]),
    ),
    http.get('*/api/v1/workspaces/w1/agent-runs', () =>
      ok({
        items: [
          { id: 'run-1', state: 'succeeded', createdAt: '2026-12-01T09:00:00Z' },
          { id: 'run-2', state: 'running', createdAt: '2026-12-01T08:00:00Z' },
        ],
        nextCursor: null,
      }),
    ),
  ];
}

function renderOverview(session: SessionState) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={createApiClient()}>
        <SessionProvider value={session}>
          <MemoryRouter initialEntries={['/overview']}>
            <Routes>
              <Route path="/overview" element={<OverviewPage />} />
              <Route path="/channels" element={<div>渠道页面</div>} />
            </Routes>
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

describe('工作台页面', () => {
  it('平台管理员选择租户与工作空间后展示数量与最近运行', async () => {
    server.use(
      http.get('*/api/v1/tenants', () =>
        ok([{ id: 't1', name: '租户 A', status: 'active' }]),
      ),
      http.get('*/api/v1/workspaces', () =>
        ok([{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }]),
      ),
      ...dashboardHandlers(),
    );

    renderOverview(platformAdmin);

    await waitFor(() =>
      expect(screen.getByTestId('metric-租户数').textContent).toBe('1'),
    );
    expect(
      (screen.getByLabelText('工作空间') as HTMLSelectElement).disabled,
    ).toBe(true);

    await userEvent.selectOptions(screen.getByLabelText('租户'), 't1');
    await waitFor(() =>
      expect(
        (screen.getByLabelText('工作空间') as HTMLSelectElement).disabled,
      ).toBe(false),
    );
    await waitFor(() =>
      expect(screen.getByTestId('metric-当前租户工作空间数').textContent).toBe('1'),
    );

    await userEvent.selectOptions(screen.getByLabelText('工作空间'), 'w1');

    await waitFor(() =>
      expect(screen.getByTestId('metric-渠道').textContent).toBe('2'),
    );
    expect(screen.getByTestId('metric-Agent').textContent).toBe('3');
    expect(screen.getByTestId('metric-知识库').textContent).toBe('1');
    expect(screen.getByTestId('metric-工具').textContent).toBe('4');
    expect(screen.getByTestId('metric-接管记录').textContent).toBe('5');
    expect(screen.getByTestId('metric-待处理离线留言').textContent).toBe('6');
    expect(screen.getByTestId('metric-待审批工具').textContent).toBe('7');

    const runLink = screen.getByRole('link', { name: 'run-1' });
    expect(runLink.getAttribute('href')).toBe('/runs/run-1');
    expect(screen.getByText('运营指标（解决率、用量、成本）将在 M6 交付，当前暂未启用。')).toBeDefined();

    await userEvent.click(screen.getByRole('link', { name: '渠道' }));
    expect(screen.getByText('渠道页面')).toBeDefined();
  });

  it('租户管理员只看到自己租户的工作空间入口', async () => {
    server.use(
      http.get('*/api/v1/workspaces', () =>
        ok([{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }]),
      ),
      ...dashboardHandlers(),
    );

    renderOverview(tenantAdmin);

    expect(screen.queryByLabelText('租户')).toBeNull();
    await waitFor(() =>
      expect(screen.getByRole('option', { name: '空间 A' })).toBeDefined(),
    );
    await userEvent.selectOptions(screen.getByLabelText('工作空间'), 'w1');

    await waitFor(() =>
      expect(screen.getByTestId('metric-渠道').textContent).toBe('2'),
    );
  });

  it('指标加载失败时展示重试入口', async () => {
    let attempts = 0;
    server.use(
      http.get('*/api/v1/workspaces', () =>
        ok([{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }]),
      ),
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
      expect(screen.getByRole('option', { name: '空间 A' })).toBeDefined(),
    );
    await userEvent.selectOptions(screen.getByLabelText('工作空间'), 'w1');

    await waitFor(() =>
      expect(screen.getByTestId('metric-渠道').textContent).toBe('—'),
    );
    expect(screen.getByRole('alert')).toBeDefined();

    await userEvent.click(screen.getAllByRole('button', { name: '重试' })[0]!);
    await waitFor(() => expect(attempts).toBe(2));
  });
});
