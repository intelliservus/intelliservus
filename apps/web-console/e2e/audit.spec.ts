import { expect, test, type Page } from '@playwright/test';

function errorBody(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 'e2e-trace' },
  };
}

async function mockApi(page: Page) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const search = new URL(request.url()).searchParams;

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
            scope: 'tenant',
            tenant_id: 't1',
            permissions: ['audit:read'],
          },
          meta: { request_id: 'r' },
        },
      });
    }
    if (path.endsWith('/auth/logout')) {
      return route.fulfill({ status: 204, body: '' });
    }
    if (path === '/api/v1/audit-logs') {
      const cursor = search.get('cursor');
      if (cursor === 'cursor-1') {
        return route.fulfill({
          json: {
            data: {
              items: [
                {
                  id: 2,
                  actorType: 'user',
                  actorId: 'u2',
                  action: 'user.login',
                  resourceType: 'session',
                  decision: 'allow',
                  details: {},
                  createdAt: '2026-11-30T11:00:00Z',
                },
              ],
              next_cursor: null,
            },
            meta: { request_id: 'r' },
          },
        });
      }
      return route.fulfill({
        json: {
          data: {
            items: [
              {
                id: 1,
                actorType: 'user',
                actorId: 'u1',
                action: 'tenant.update',
                resourceType: 'tenant',
                resourceId: 't1',
                decision: 'deny',
                details: { foo: 'bar' },
                createdAt: '2026-11-30T10:00:00Z',
              },
            ],
            next_cursor: 'cursor-1',
          },
          meta: { request_id: 'r' },
        },
      });
    }

    return route.fulfill({ status: 404, json: errorBody('RESOURCE_NOT_FOUND') });
  });
}

test('登录后查询、过滤并翻页审计日志', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');

  await page.getByLabel('邮箱').fill('admin@example.com');
  await page.getByLabel('密码').fill('password123');
  await page.getByRole('button', { name: '登录' }).click();
  await page.waitForURL((url) => !['/', '/login'].includes(url.pathname));

  await page.getByRole('link', { name: '审计', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: '审计' })).toBeVisible();
  await expect(page.getByText('tenant.update')).toBeVisible();
  await expect(page.getByRole('table').getByText('deny')).toBeVisible();

  await page.getByRole('button', { name: '下一页' }).click();
  await expect(page.getByText('user.login')).toBeVisible();
  await page.getByRole('button', { name: '上一页' }).click();
  await expect(page.getByText('tenant.update')).toBeVisible();

  await page.getByLabel('动作').fill('tenant.update');
  await page.getByRole('button', { name: '查询' }).click();
  await expect(page.getByText('tenant.update')).toBeVisible();

  await page.getByRole('button', { name: '展开' }).click();
  await expect(page.getByText(/"foo": "bar"/)).toBeVisible();
});
