import { expect, test, type Page } from '@playwright/test';

const permissions = [
  'overview:read',
  'tenant:read',
  'workspace:read',
  'handoff:read',
  'handoff:manage',
  'run:read',
  'run:confirm',
  'tool:approve',
];

function errorBody(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 'e2e-trace' },
  };
}

async function mockApi(page: Page) {
  let drafts = [
    {
      id: 'd1',
      agentRunId: 'r1',
      conversationId: 'c1',
      content: '建议回复',
      state: 'pending',
      sourceAutonomy: 'A1',
      createdAt: '2026-12-01T10:00:00Z',
      expiresAt: '2026-12-01T10:30:00Z',
    },
  ];
  let approvals = [
    {
      id: 'a1',
      executionId: 'e1',
      riskLevel: 'R2',
      state: 'pending',
      requestedAt: '2026-12-01T09:00:00Z',
    },
  ];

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
    if (path === '/api/v1/workspaces/w1/channels' && method === 'GET') {
      return ok({
        mapping: {
          id: 'm1',
          workspaceId: 'w1',
          accountId: '1',
          status: 'active',
          provisioningStep: 'done',
        },
        channels: [],
      });
    }
    if (path === '/api/v1/workspaces/w1/handoffs' && method === 'GET') {
      return ok([
        {
          id: 'h1',
          conversationId: 'c1',
          reason: '客户要求人工',
          status: 'pending',
          attempts: 1,
        },
      ]);
    }
    if (path === '/api/v1/workspaces/w1/reply-drafts' && method === 'GET') {
      return ok({ items: drafts, next_cursor: null });
    }
    if (path === '/api/v1/workspaces/w1/offline-messages' && method === 'GET') {
      return ok([]);
    }
    if (path === '/api/v1/workspaces/w1/tool-approvals' && method === 'GET') {
      return ok(approvals);
    }
    if (path === '/api/v1/workspaces/w1/agent-runs' && method === 'GET') {
      return ok({ items: [], next_cursor: null });
    }
    if (path === '/api/v1/drafts/d1/confirm' && method === 'POST') {
      drafts = [];
      return ok({ id: 'd1', state: 'sent' });
    }
    if (path === '/api/v1/tools/executions/e1/approve' && method === 'POST') {
      approvals = [];
      return ok({ executionId: 'e1', state: 'SUCCEEDED', result: {} });
    }

    return route.fulfill({ status: 404, json: errorBody('RESOURCE_NOT_FOUND') });
  });
}

test('登录后在待办中心处理草稿与工具审批', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');

  await page.getByLabel('邮箱').fill('admin@example.com');
  await page.getByLabel('密码').fill('password123');
  await page.getByRole('button', { name: '登录' }).click();
  await page.waitForURL((url) => !['/', '/login'].includes(url.pathname));

  await page.getByRole('link', { name: '待办中心', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: '待办中心' })).toBeVisible();
  await page.getByRole('button', { name: '切换范围' }).click();
  await page.getByLabel('租户').selectOption('t1');
  await expect(page.getByLabel('工作空间')).toBeEnabled();
  await page.getByLabel('工作空间').selectOption('w1');

  await expect(page.getByText('客户要求人工').first()).toBeVisible();
  await expect(page.getByRole('tab', { name: /A1 草稿/ })).toContainText('1');

  await page.getByRole('tab', { name: /A1 草稿/ }).click();
  await page.getByLabel('草稿内容').fill('修改后的回复');
  await page.getByRole('button', { name: '确认发送' }).click();
  await expect(page.getByText('当前没有待处理项。')).toBeVisible();

  await page.getByRole('tab', { name: /工具审批/ }).click();
  await page.getByRole('button', { name: '批准执行' }).click();
  await expect(page.getByText('当前没有待处理项。')).toBeVisible();
});
