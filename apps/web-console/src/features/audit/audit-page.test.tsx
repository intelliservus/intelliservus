import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { SessionProvider, type SessionState } from '@/app/session';
import { AuditPage } from '@/features/audit/audit-page';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const session: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '审计员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['audit:read'],
};

function errorEnvelope(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 't1' },
  };
}

function log(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    actorType: 'user',
    actorId: 'u1',
    action: 'tenant.update',
    resourceType: 'tenant',
    resourceId: 't1',
    tenantId: 't1',
    workspaceId: null,
    decision: 'allow',
    details: { foo: 'bar' },
    createdAt: '2026-11-30T10:00:00Z',
    ...overrides,
  };
}

function renderAudit() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={createApiClient()}>
        <SessionProvider value={session}>
          <MemoryRouter>
            <AuditPage />
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

describe('审计页面', () => {
  it('展示记录并展开详情', async () => {
    server.use(
      http.get('*/api/v1/audit-logs', () =>
        HttpResponse.json({
          data: { items: [log()], next_cursor: null },
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderAudit();
    await waitFor(() => expect(screen.getByText('tenant.update')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '展开' }));

    expect(screen.getByText(/"foo": "bar"/)).toBeDefined();
    await userEvent.click(screen.getByRole('button', { name: '收起' }));
    expect(screen.queryByText(/"foo": "bar"/)).toBeNull();
  });

  it('按过滤条件查询并编码参数', async () => {
    let search: URLSearchParams | null = null;
    server.use(
      http.get('*/api/v1/audit-logs', ({ request }) => {
        search = new URL(request.url).searchParams;
        return HttpResponse.json({
          data: { items: [log({ decision: 'deny' })], next_cursor: null },
          meta: { request_id: 'r' },
        });
      }),
    );

    renderAudit();
    await waitFor(() => expect(screen.getByText('tenant.update')).toBeDefined());

    await userEvent.type(screen.getByLabelText('动作'), 'tenant.update');
    await userEvent.selectOptions(screen.getByLabelText('决定'), 'deny');
    await userEvent.type(screen.getByLabelText('资源类型'), 'tenant');
    await userEvent.type(screen.getByLabelText('操作者 ID'), 'u1');
    fireEvent.change(screen.getByLabelText('开始时间'), {
      target: { value: '2026-11-30T09:00' },
    });
    fireEvent.change(screen.getByLabelText('结束时间'), {
      target: { value: '2026-11-30T11:00' },
    });
    await userEvent.click(screen.getByRole('button', { name: '查询' }));

    await waitFor(() => expect(search).not.toBeNull());
    expect(search!.get('action')).toBe('tenant.update');
    expect(search!.get('decision')).toBe('deny');
    expect(search!.get('resourceType')).toBe('tenant');
    expect(search!.get('actorId')).toBe('u1');
    expect(search!.get('start')).toBe('2026-11-30T09:00');
    expect(search!.get('end')).toBe('2026-11-30T11:00');
    expect(search!.get('limit')).toBe('20');
  });

  it('使用 cursor 翻页与返回上一页', async () => {
    const cursors: Array<string | null> = [];
    server.use(
      http.get('*/api/v1/audit-logs', ({ request }) => {
        const cursor = new URL(request.url).searchParams.get('cursor');
        cursors.push(cursor);
        if (!cursor) {
          return HttpResponse.json({
            data: { items: [log({ id: 1, action: 'first' })], next_cursor: 'cursor-1' },
            meta: { request_id: 'r' },
          });
        }
        return HttpResponse.json({
          data: { items: [log({ id: 2, action: 'second' })], next_cursor: null },
          meta: { request_id: 'r' },
        });
      }),
    );

    renderAudit();
    await waitFor(() => expect(screen.getByText('first')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '下一页' }));
    await waitFor(() => expect(screen.getByText('second')).toBeDefined());
    expect(cursors).toEqual([null, 'cursor-1']);

    await userEvent.click(screen.getByRole('button', { name: '上一页' }));
    await waitFor(() => expect(screen.getByText('first')).toBeDefined());
    expect(cursors).toEqual([null, 'cursor-1', null]);
  });

  it('过滤条件变化后从第一页重新查询', async () => {
    const cursors: Array<string | null> = [];
    server.use(
      http.get('*/api/v1/audit-logs', ({ request }) => {
        const params = new URL(request.url).searchParams;
        cursors.push(params.get('cursor'));
        return HttpResponse.json({
          data: { items: [log()], next_cursor: params.get('cursor') ? null : 'cursor-1' },
          meta: { request_id: 'r' },
        });
      }),
    );

    renderAudit();
    await waitFor(() => expect(screen.getByText('tenant.update')).toBeDefined());
    await userEvent.click(screen.getByRole('button', { name: '下一页' }));
    await waitFor(() => expect(cursors).toEqual([null, 'cursor-1']));

    await userEvent.type(screen.getByLabelText('动作'), 'tenant');
    await userEvent.click(screen.getByRole('button', { name: '查询' }));

    await waitFor(() => expect(cursors[cursors.length - 1]).toBeNull());
  });

  it('空列表显示空态', async () => {
    server.use(
      http.get('*/api/v1/audit-logs', () =>
        HttpResponse.json({
          data: { items: [], next_cursor: null },
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderAudit();
    await waitFor(() => expect(screen.getByText('暂无审计记录')).toBeDefined());
  });

  it('加载失败显示可重试错误', async () => {
    let calls = 0;
    server.use(
      http.get('*/api/v1/audit-logs', () => {
        calls += 1;
        if (calls === 1) {
          return HttpResponse.json(errorEnvelope('SYS_INTERNAL'), { status: 500 });
        }
        return HttpResponse.json({
          data: { items: [log()], next_cursor: null },
          meta: { request_id: 'r' },
        });
      }),
    );

    renderAudit();
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('测试错误');

    await userEvent.click(screen.getByRole('button', { name: '重试' }));
    await waitFor(() => expect(screen.getByText('tenant.update')).toBeDefined());
  });
});
