import { expect, test, type Page } from '@playwright/test';

const permissions = ['tenant:read', 'workspace:read', 'run:read', 'run:cancel'];

function errorBody(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 'e2e-trace' },
  };
}

function run(id: string, state: string, overrides: Record<string, unknown> = {}) {
  return {
    id,
    workspaceId: 'w1',
    conversationId: 'c1',
    inputMessageId: 'm1',
    agentId: 'a1',
    agentVersionId: 'v1',
    state,
    model: 'fake-model',
    inputTokens: 10,
    outputTokens: 20,
    traceId: `trace-${id}`,
    startedAt: '2026-12-01T09:00:00Z',
    finishedAt: '2026-12-01T09:00:02Z',
    createdAt: '2026-12-01T09:00:00Z',
    ...overrides,
  };
}

async function mockApi(page: Page) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();
    const ok = (data: unknown) =>
      route.fulfill({ json: { data, meta: { request_id: 'r' } } });

    if (path.endsWith('/auth/refresh')) {
      return route.fulfill({ status: 401, json: errorBody('AUTH_TOKEN_MISSING') });
    }
    if (path.endsWith('/auth/login')) {
      return ok({ access_token: 'e2e-token', expires_in: 900 });
    }
    if (path.endsWith('/auth/me')) {
      return ok({
        user: { id: 'u1', display_name: 'E2E 用户' },
        scope: 'platform',
        tenant_id: null,
        permissions,
      });
    }
    if (path.endsWith('/auth/logout')) {
      return route.fulfill({ status: 204, body: '' });
    }
    if (path === '/api/v1/tenants' && method === 'GET') {
      return ok([{ id: 't1', name: '租户 A', status: 'active' }]);
    }
    if (path === '/api/v1/workspaces' && method === 'GET') {
      return ok([{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }]);
    }
    if (path === '/api/v1/workspaces/w1/agents' && method === 'GET') {
      return ok([{ id: 'a1', name: '售后 Agent' }]);
    }
    if (path === '/api/v1/workspaces/w1/agent-runs' && method === 'GET') {
      const state = new URL(request.url()).searchParams.get('state');
      const items =
        state === 'failed'
          ? [run('r2', 'failed', { errorCode: 'MODEL_UNAVAILABLE' })]
          : [run('r1', 'succeeded'), run('r2', 'failed', { errorCode: 'MODEL_UNAVAILABLE' })];
      return ok({ items, next_cursor: null });
    }
    if (path === '/api/v1/agent-runs/r2' && method === 'GET') {
      return ok(run('r2', 'failed', { errorCode: 'MODEL_UNAVAILABLE' }));
    }
    if (path === '/api/v1/agent-runs/r2/trace' && method === 'GET') {
      return ok({
        runId: 'r2',
        traceId: 'trace-r2',
        webhook: { deliveryId: 'd1' },
        message: { id: 'm1' },
        processing: [{ id: 'p1', type: 'agent_run' }],
        conversation: { id: 'c1', stateVersion: 1 },
        run: { state: 'failed' },
        modelCalls: [],
        retrieval: { citations: [] },
        tools: [],
        delivery: null,
      });
    }

    return route.fulfill({ status: 404, json: errorBody('RESOURCE_NOT_FOUND') });
  });
}

test('登录后查看 Run 列表、筛选并打开 Trace', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');

  await page.getByLabel('邮箱').fill('admin@example.com');
  await page.getByLabel('密码').fill('password123');
  await page.getByRole('button', { name: '登录' }).click();
  await page.waitForURL((url) => !['/', '/login'].includes(url.pathname));

  await page.getByRole('link', { name: '运行', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: '运行' })).toBeVisible();

  await page.getByRole('button', { name: '切换范围' }).click();
  await page.getByLabel('租户').selectOption('t1');
  await expect(page.getByLabel('工作空间')).toBeEnabled();
  await page.getByLabel('工作空间').selectOption('w1');

  await expect(page.getByText('售后 Agent').first()).toBeVisible();
  await expect(page.getByRole('cell', { name: '成功' })).toBeVisible();

  await page.getByLabel('运行状态').selectOption('failed');
  await expect(page.getByRole('cell', { name: '失败' }).first()).toBeVisible();

  await page.getByRole('link', { name: '查看' }).click();
  await expect(page.getByRole('heading', { level: 1, name: '运行详情' })).toBeVisible();
  await expect(page.getByText('Webhook')).toBeVisible();
  await expect(page.getByText('失败').first()).toBeVisible();
});
