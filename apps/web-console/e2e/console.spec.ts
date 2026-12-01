import { expect, test, type Page } from '@playwright/test';

const permissions = [
  'tenant:read',
  'tenant:manage',
  'workspace:read',
  'workspace:manage',
  'member:manage',
  'run:read',
];

function errorBody(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 'e2e-trace' },
  };
}

async function mockConsoleApi(page: Page) {
  const members = [{ userId: 'u1', roleName: 'agent', displayName: '客服甲' }];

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
    if (path === '/api/v1/tenants/t1' && method === 'GET') {
      return route.fulfill({
        json: { data: { id: 't1', name: '租户 A', status: 'active' }, meta: { request_id: 'r' } },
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
    if (path === '/api/v1/workspaces/w1/members' && method === 'GET') {
      return route.fulfill({ json: { data: members, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/workspaces/w1/members/u1' && method === 'PATCH') {
      const body = request.postDataJSON() as { role: 'tenant_admin' | 'agent' };
      const member = members[0];
      if (member) {
        member.roleName = body.role;
      }
      return route.fulfill({
        json: { data: { userId: 'u1', roleName: body.role }, meta: { request_id: 'r' } },
      });
    }

    return route.fulfill({ status: 404, json: errorBody('RESOURCE_NOT_FOUND') });
  });
}

test('登录后从页面验证租户、工作空间与成员角色', async ({ page }) => {
  await mockConsoleApi(page);
  await page.goto('/');

  await page.getByLabel('邮箱').fill('admin@example.com');
  await page.getByLabel('密码').fill('password123');
  await page.getByRole('button', { name: '登录' }).click();
  await page.waitForURL((url) => !['/', '/login'].includes(url.pathname));

  // 租户
  await page.getByRole('button', { name: '收起导航' }).click();
  await expect(page.getByRole('button', { name: '展开导航' })).toBeVisible();
  await page.getByRole('button', { name: '展开导航' }).click();

  await page.getByRole('link', { name: '租户', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: '租户' })).toBeVisible();
  await expect(page.getByRole('link', { name: '租户 A' })).toBeVisible();
  await page.getByRole('link', { name: '租户 A' }).click();
  await expect(page.getByRole('heading', { level: 1, name: '租户详情' })).toBeVisible();

  // 工作空间：平台管理员先选租户
  await page.getByRole('link', { name: '工作空间', exact: true }).click();
  await page.getByLabel('目标租户').selectOption('t1');
  await expect(page.getByText('空间 A')).toBeVisible();

  // 成员：修改角色
  await page.getByRole('link', { name: '成员', exact: true }).click();
  await expect(page.getByText('客服甲')).toBeVisible();
  await page.getByLabel('角色 u1').selectOption('tenant_admin');
  await expect(page.getByLabel('角色 u1')).toHaveValue('tenant_admin');
});
