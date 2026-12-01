import { expect, test, type Page } from '@playwright/test';

const permissions = [
  'tenant:read',
  'workspace:read',
  'handoff:read',
  'handoff:manage',
  'run:confirm',
  'tool:approve',
];

function errorBody(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 'e2e-trace' },
  };
}

async function mockApi(page: Page) {
  let drafts: Record<string, unknown>[] = [
    {
      id: 'd1',
      agentRunId: 'r1',
      conversationId: 'c1',
      content: '建议回复',
      confirmedContent: null,
      state: 'pending',
      sourceAutonomy: 'A1',
      createdAt: '2026-11-30T10:00:00Z',
      expiresAt: '2026-11-30T10:30:00Z',
    },
  ];
  let approvals = [
    {
      id: 'ap1',
      executionId: 'e1',
      riskLevel: 'R2',
      state: 'pending',
      requestedAt: '2026-11-30T10:00:00Z',
      expiresAt: '2026-11-30T10:30:00Z',
    },
  ];

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();

    if (path.endsWith('/auth/refresh')) {
      return route.fulfill({ status: 401, json: errorBody('AUTH_TOKEN_MISSING') });
    }
    if (path.endsWith('/auth/login')) {
      return route.fulfill({
        json: { data: { access_token: 'e2e-token', expires_in: 900 }, meta: { request_id: 'r' } },
      });
    }
    if (path.endsWith('/auth/me')) {
      return route.fulfill({
        json: {
          data: {
            user: { id: 'u1', display_name: 'E2E 用户' },
            scope: 'platform',
            tenant_id: null,
            permissions,
          },
          meta: { request_id: 'r' },
        },
      });
    }
    if (path.endsWith('/auth/logout')) {
      return route.fulfill({ status: 204, body: '' });
    }
    if (path === '/api/v1/tenants' && method === 'GET') {
      return route.fulfill({
        json: {
          data: [{ id: 't1', name: '租户 A', status: 'active' }],
          meta: { request_id: 'r' },
        },
      });
    }
    if (path === '/api/v1/workspaces' && method === 'GET') {
      return route.fulfill({
        json: {
          data: [{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }],
          meta: { request_id: 'r' },
        },
      });
    }
    if (path === '/api/v1/workspaces/w1/handoffs' && method === 'GET') {
      return route.fulfill({ json: { data: [], meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/workspaces/w1/handoff-settings' && method === 'GET') {
      return route.fulfill({
        json: {
          data: {
            workspaceId: 'w1',
            timezone: 'UTC',
            weeklyHours: {},
            holidays: [],
            offlineMessage: '',
            expectedReply: '',
            manualOffline: false,
            recoveryStrategy: 'resume_ai',
          },
          meta: { request_id: 'r' },
        },
      });
    }
    if (path === '/api/v1/workspaces/w1/offline-messages' && method === 'GET') {
      return route.fulfill({ json: { data: [], meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/workspaces/w1/tool-approvals' && method === 'GET') {
      return route.fulfill({ json: { data: approvals, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/conversations/c1/drafts' && method === 'GET') {
      return route.fulfill({ json: { data: drafts, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/drafts/d1/confirm' && method === 'POST') {
      const body = request.postDataJSON() as { content?: string | null };
      drafts = [
        {
          ...drafts[0]!,
          state: 'sent',
          confirmedContent: body.content ?? '建议回复',
        },
      ];
      return route.fulfill({ json: { data: drafts[0], meta: { request_id: 'r2' } } });
    }
    if (path === '/api/v1/tools/executions/e1/approve' && method === 'POST') {
      approvals = [];
      return route.fulfill({
        json: { data: { executionId: 'e1', state: 'SUCCEEDED', result: {} }, meta: { request_id: 'r' } },
      });
    }

    return route.fulfill({ status: 404, json: errorBody('RESOURCE_NOT_FOUND') });
  });
}

test('登录后确认 A1 草稿并批准工具执行', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');

  await page.getByLabel('邮箱').fill('admin@example.com');
  await page.getByLabel('密码').fill('password123');
  await page.getByRole('button', { name: '登录' }).click();
  await page.waitForURL((url) => !['/', '/login'].includes(url.pathname));

  await page.getByRole('link', { name: 'AI 待办', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'AI 待办' })).toBeVisible();
  await page.getByRole('button', { name: '切换范围' }).click();
  await page.getByLabel('租户').selectOption('t1');
  await expect(page.getByLabel('工作空间')).toBeEnabled();
  await page.getByLabel('工作空间').selectOption('w1');

  // A1 草稿
  await page.getByLabel('会话 ID', { exact: true }).fill('c1');
  await page.getByRole('button', { name: '查询草稿' }).click();
  await expect(page.getByLabel('草稿内容 d1')).toBeVisible();
  await page.getByLabel('草稿内容 d1').fill('修改后的回复');
  await page.getByRole('button', { name: '确认发送' }).click();
  await expect(page.getByText('已发送')).toBeVisible();

  // 工具审批
  await expect(page.getByText('e1')).toBeVisible();
  await page.getByLabel('审批备注 e1').fill('已核验');
  await page.getByRole('button', { name: '批准执行' }).click();
  await page.getByRole('dialog').getByRole('button', { name: '批准' }).click();
  await expect(page.getByText('暂无待审批执行')).toBeVisible();
});
