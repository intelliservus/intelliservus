import { expect, test, type Page } from '@playwright/test';

const permissions = [
  'tenant:read',
  'workspace:read',
  'handoff:read',
  'handoff:manage',
];

function errorBody(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 'e2e-trace' },
  };
}

async function mockApi(page: Page) {
  const settings = {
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
  let handoffs: Record<string, unknown>[] = [];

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
      return route.fulfill({ json: { data: handoffs, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/workspaces/w1/handoff-settings' && method === 'GET') {
      return route.fulfill({ json: { data: settings, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/workspaces/w1/handoff-settings' && method === 'PUT') {
      const body = request.postDataJSON() as Record<string, unknown>;
      Object.assign(settings, {
        timezone: body.timezone,
        weeklyHours: body.weekly_hours,
        holidays: body.holidays,
        offlineMessage: body.offline_message,
        expectedReply: body.expected_reply,
        manualOffline: body.manual_offline,
        recoveryStrategy: body.recovery_strategy,
        chatwootTeamId: body.chatwoot_team_id,
        chatwootAssigneeId: body.chatwoot_assignee_id,
      });
      return route.fulfill({ json: { data: settings, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/workspaces/w1/offline-messages' && method === 'GET') {
      return route.fulfill({ json: { data: [], meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/workspaces/w1/tool-approvals' && method === 'GET') {
      return route.fulfill({ json: { data: [], meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/conversations/c1/handoff' && method === 'POST') {
      const created = {
        id: 'h1',
        conversationId: 'c1',
        reason: '客户要求',
        status: 'pending',
      };
      handoffs = [created];
      return route.fulfill({ json: { data: created, meta: { request_id: 'r' } }, status: 201 });
    }

    return route.fulfill({ status: 404, json: errorBody('RESOURCE_NOT_FOUND') });
  });
}

test('登录后编辑工作时间并手动创建接管', async ({ page }) => {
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

  await page.getByRole('button', { name: '添加时段' }).first().click();
  await page.getByLabel('节假日日期').fill('2026-12-25');
  await page.getByRole('button', { name: '添加节假日' }).click();
  await page.getByLabel('Chatwoot Team ID').fill('7');
  await page.getByLabel('Chatwoot Assignee ID').fill('8');
  await page.getByRole('button', { name: '保存设置' }).click();
  await expect(page.getByText('接管设置已保存')).toBeVisible();

  await page.getByLabel('接管会话 ID').fill('c1');
  await page.getByLabel('接管原因').fill('客户要求');
  await page.getByRole('button', { name: '创建接管' }).click();
  await expect(page.getByText('接管已创建')).toBeVisible();
  await expect(page.getByText('客户要求')).toBeVisible();
});
