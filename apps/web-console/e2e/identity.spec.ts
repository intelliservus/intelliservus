import { expect, test, type Page } from '@playwright/test';

const permissions = [
  'tenant:read',
  'workspace:read',
  'identity:read',
  'identity:manage',
];

function errorBody(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 'e2e-trace' },
  };
}

async function mockApi(page: Page) {
  const config = {
    issuers: [
      {
        issuer: 'https://idp.example.com',
        jwksUrl: 'https://idp.example.com/jwks',
        algorithms: ['ES256'],
      },
    ],
    widgetSecrets: [{ channelId: 'ch1', configured: false }],
  };
  let links = [
    {
      id: 'l1',
      contactId: 'c1',
      customerIdentityId: 'ci1',
      source: 'enterprise_sso',
      status: 'active',
      verifiedAt: '2026-11-30T10:00:00Z',
      expiresAt: '2026-12-30T10:00:00Z',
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
    if (path === '/api/v1/workspaces/w1/identity-config' && method === 'GET') {
      return route.fulfill({ json: { data: config, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/workspaces/w1/identity-config' && method === 'PUT') {
      const body = request.postDataJSON() as {
        issuers: { issuer: string; jwks_url: string; algorithms?: string[] }[];
        widget_secrets?: { channel_id: string; secret: string }[];
      };
      config.issuers = body.issuers.map((issuer) => ({
        issuer: issuer.issuer,
        jwksUrl: issuer.jwks_url,
        algorithms: issuer.algorithms ?? ['ES256'],
      }));
      if (body.widget_secrets?.length) {
        config.widgetSecrets = config.widgetSecrets.map((item) => ({
          ...item,
          configured: item.configured || body.widget_secrets!.some((s) => s.channel_id === item.channelId),
        }));
      }
      return route.fulfill({ json: { data: config, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/workspaces/w1/identity-links' && method === 'GET') {
      return route.fulfill({ json: { data: links, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/workspaces/w1/identity-links/l1' && method === 'DELETE') {
      links = [];
      return route.fulfill({ status: 204, body: '' });
    }

    return route.fulfill({ status: 404, json: errorBody('RESOURCE_NOT_FOUND') });
  });
}

test('登录后保存身份配置并吊销身份链接', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');

  await page.getByLabel('邮箱').fill('admin@example.com');
  await page.getByLabel('密码').fill('password123');
  await page.getByRole('button', { name: '登录' }).click();
  await page.waitForURL((url) => !['/', '/login'].includes(url.pathname));

  await page.getByRole('link', { name: '身份', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: '身份' })).toBeVisible();
  await page.getByRole('button', { name: '切换范围' }).click();
  await page.getByLabel('租户').selectOption('t1');
  await expect(page.getByLabel('工作空间')).toBeEnabled();
  await page.getByLabel('工作空间').selectOption('w1');

  await expect(page.getByLabel('issuer 1')).toHaveValue('https://idp.example.com');
  await expect(page.getByText('c1')).toBeVisible();

  await page.getByRole('button', { name: '添加 issuer' }).click();
  await page.getByLabel('issuer 2').fill('https://idp2.example.com');
  await page.getByLabel('JWKS URL 2').fill('https://idp2.example.com/jwks');
  await page.getByRole('button', { name: '保存配置' }).click();
  await expect(page.getByText('身份配置已保存')).toBeVisible();
  await expect(page.getByLabel('issuer 2')).toHaveValue('https://idp2.example.com');

  await page.getByRole('button', { name: '吊销' }).click();
  await page.getByRole('dialog').getByRole('button', { name: '吊销' }).click();
  await expect(page.getByText('暂无身份链接')).toBeVisible();
});
