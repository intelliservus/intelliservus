import { expect, test, type Page } from '@playwright/test';

const permissions = [
  'overview:read',
  'tenant:read',
  'workspace:read',
  'channel:read',
  'agent:read',
  'knowledge:read',
  'tool:read',
  'handoff:read',
  'run:read',
];

function errorBody(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 'e2e-trace' },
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
      return ok([{ id: 't1', name: '租户 A', status: 'active' }]);
    }
    if (path === '/api/v1/workspaces' && method === 'GET') {
      return ok([{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }]);
    }
    if (path === '/api/v1/workspaces/w1/channels' && method === 'GET') {
      return ok({ mapping: null, channels: [{ id: 'ch1' }, { id: 'ch2' }] });
    }
    if (path === '/api/v1/workspaces/w1/agents' && method === 'GET') {
      return ok([{ id: 'a1' }, { id: 'a2' }, { id: 'a3' }]);
    }
    if (path === '/api/v1/workspaces/w1/knowledge-bases' && method === 'GET') {
      return ok([{ id: 'kb1' }]);
    }
    if (path === '/api/v1/workspaces/w1/tools' && method === 'GET') {
      return ok([{ id: 'tl1' }, { id: 'tl2' }, { id: 'tl3' }, { id: 'tl4' }]);
    }
    if (path === '/api/v1/workspaces/w1/handoffs' && method === 'GET') {
      return ok(
        [1, 2, 3, 4, 5].map((n) => ({
          id: `h${n}`,
          status: 'pending',
          conversationId: `c${n}`,
          reason: '客户要求人工',
        })),
      );
    }
    if (path === '/api/v1/workspaces/w1/offline-messages' && method === 'GET') {
      return ok([1, 2, 3, 4, 5, 6].map((n) => ({ id: `o${n}` })));
    }
    if (path === '/api/v1/workspaces/w1/tool-approvals' && method === 'GET') {
      return ok([1, 2, 3, 4, 5, 6, 7].map((n) => ({ id: `p${n}`, state: 'pending' })));
    }
    if (path === '/api/v1/workspaces/w1/reply-drafts' && method === 'GET') {
      return ok({
        items: [1, 2, 3, 4, 5, 6, 7, 8].map((n) => ({ id: `d${n}`, content: `建议 ${n}` })),
        next_cursor: null,
      });
    }
    if (path === '/api/v1/workspaces/w1/agent-runs' && method === 'GET') {
      const url = new URL(request.url());
      if (url.searchParams.get('state') === 'failed') {
        return ok({
          items: [{ id: 'run-f', state: 'failed', agentId: 'a1', createdAt: '2026-12-01T07:00:00Z' }],
          next_cursor: null,
        });
      }
      return ok({
        items: [{ id: 'run-1', state: 'succeeded', agentId: 'a1', createdAt: '2026-12-01T09:00:00Z' }],
        next_cursor: null,
      });
    }

    return route.fulfill({ status: 404, json: errorBody('RESOURCE_NOT_FOUND') });
  });
}

test('登录后在工作台查看关键状态与最近运行', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');

  await page.getByLabel('邮箱').fill('admin@example.com');
  await page.getByLabel('密码').fill('password123');
  await page.getByRole('button', { name: '登录' }).click();
  await page.waitForURL((url) => !['/', '/login'].includes(url.pathname));

  await page.getByRole('link', { name: '工作台', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: '工作台' })).toBeVisible();
  await expect(page.getByTestId('metric-租户数')).toHaveText('1');

  await page.getByRole('button', { name: '切换范围' }).click();
  await expect(page.getByLabel('工作空间')).toBeDisabled();
  await page.getByLabel('租户').selectOption('t1');
  await expect(page.getByTestId('metric-当前租户工作空间数')).toHaveText('1');
  await page.getByLabel('工作空间').selectOption('w1');
  await expect(page.getByRole('button', { name: '切换范围' })).toContainText('空间 A');

  await expect(page.getByTestId('metric-渠道')).toHaveText('2');
  await expect(page.getByTestId('metric-AI 智能体')).toHaveText('3');
  await expect(page.getByTestId('metric-知识库')).toHaveText('1');
  await expect(page.getByTestId('metric-工具')).toHaveText('4');
  await expect(page.getByTestId('attention-待接管')).toHaveText('5');
  await expect(page.getByTestId('attention-待确认草稿')).toHaveText('8');
  await expect(page.getByTestId('attention-待审批工具')).toHaveText('7');
  await expect(page.getByTestId('attention-离线留言')).toHaveText('6');
  await expect(page.getByTestId('attention-失败 Run')).toHaveText('1');

  await expect(page.getByRole('link', { name: '查看', exact: true }).first()).toHaveAttribute(
    'href',
    '/runs/run-1?tenant=t1&workspace=w1',
  );
  await expect(page.getByText('运营指标（解决率、用量、成本）将在 M6 交付，当前暂未启用。')).toBeVisible();

  await page.getByRole('link', { name: /待接管/ }).click();
  await page.waitForURL('**/queues**');
  await expect(page.getByRole('heading', { level: 1, name: '待办中心' })).toBeVisible();
});
