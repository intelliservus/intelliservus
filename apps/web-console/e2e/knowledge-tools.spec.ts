import { expect, test, type Page } from '@playwright/test';

const permissions = [
  'tenant:read',
  'workspace:read',
  'knowledge:read',
  'knowledge:manage',
  'tool:read',
  'tool:manage',
];

function errorBody(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 'e2e-trace' },
  };
}

async function mockApi(page: Page) {
  const kb = { id: 'k1', workspaceId: 'w1', name: '产品手册', status: 'active' };
  const docs = [
    {
      id: 'd1',
      knowledgeBaseId: 'k1',
      name: 'guide.md',
      sourceType: 'file',
      status: 'active',
      latestVersionNo: 1,
    },
  ];
  const tool = {
    id: 't1',
    workspaceId: 'w1',
    name: '订单查询',
    description: '查询订单',
    status: 'active',
  };
  let documentCalls = 0;
  let versionCalls = 0;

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
    if (path === '/api/v1/workspaces/w1/knowledge-bases' && method === 'GET') {
      return route.fulfill({ json: { data: [kb], meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/kb/k1/documents' && method === 'GET') {
      return route.fulfill({ json: { data: docs, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/kb/k1/documents' && method === 'POST') {
      documentCalls += 1;
      const created = {
        ...docs[0]!,
        id: `d${documentCalls + 1}`,
        name: documentCalls === 1 ? 'upload.txt' : 'https://example.com/a',
        sourceType: documentCalls === 1 ? 'file' : 'url',
      };
      docs.push(created);
      return route.fulfill({
        json: { data: { document: created, jobId: 'job-1' }, meta: { request_id: 'r' } },
        status: 201,
      });
    }
    if (path === '/api/v1/documents/d1/versions' && method === 'GET') {
      return route.fulfill({
        json: {
          data: [
            { id: 'v1', documentId: 'd1', versionNo: 1, checksum: 'sha256:v1', status: 'ready' },
          ],
          meta: { request_id: 'r' },
        },
      });
    }
    if (path === '/api/v1/kb/k1/publish' && method === 'POST') {
      return route.fulfill({
        json: {
          data: {
            id: 'kv1',
            knowledgeBaseId: 'k1',
            versionNo: 1,
            snapshot: {},
            publishedAt: '2026-11-30T10:00:00Z',
          },
          meta: { request_id: 'r' },
        },
      });
    }
    if (path === '/api/v1/workspaces/w1/tools' && method === 'GET') {
      return route.fulfill({ json: { data: [tool], meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/tools/t1/versions' && method === 'POST') {
      versionCalls += 1;
      return route.fulfill({
        json: {
          data: {
            id: `v${versionCalls}`,
            toolId: 't1',
            versionNo: versionCalls,
            method: 'GET',
            urlTemplate: 'https://api.example.com/orders/{id}',
            requestSchema: {},
            responseSchema: {},
            responseFields: [],
            riskLevel: 'R1',
            timeoutMs: 15000,
            checksum: 'sha256:v1',
          },
          meta: { request_id: 'r' },
        },
        status: 201,
      });
    }
    if (path === '/api/v1/tools/t1/test' && method === 'POST') {
      return route.fulfill({
        json: {
          data: { executionId: 'e1', state: 'SUCCEEDED', result: { ok: true } },
          meta: { request_id: 'r' },
        },
      });
    }
    if (path === '/api/v1/tools/t1/credentials' && method === 'GET') {
      return route.fulfill({ json: { data: [], meta: { request_id: 'r' } } });
    }

    return route.fulfill({ status: 404, json: errorBody('RESOURCE_NOT_FOUND') });
  });
}

async function selectWorkspace(page: Page) {
  await page.getByRole('button', { name: '切换范围' }).click();
  await page.getByLabel('租户').selectOption('t1');
  await expect(page.getByLabel('工作空间')).toBeEnabled();
  await page.getByLabel('工作空间').selectOption('w1');
}

test('登录后从页面摄取并发布知识库、创建并测试工具', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');

  await page.getByLabel('邮箱').fill('admin@example.com');
  await page.getByLabel('密码').fill('password123');
  await page.getByRole('button', { name: '登录' }).click();
  await page.waitForURL((url) => !['/', '/login'].includes(url.pathname));

  // 知识库
  await page.getByRole('link', { name: '知识库', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: '知识库' })).toBeVisible();
  await selectWorkspace(page);
  await page.getByRole('button', { name: '打开' }).click();
  await expect(page.getByText('guide.md')).toBeVisible();

  await page.getByLabel('选择文件').setInputFiles({
    name: 'upload.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('hello'),
  });
  await page.getByRole('button', { name: '上传并摄取' }).click();
  await expect(page.getByText('upload.txt')).toBeVisible();

  await page.getByRole('button', { name: '发布知识库' }).click();
  await page.getByRole('dialog').getByRole('button', { name: '发布' }).click();
  await expect(page.getByText(/已发布版本 1/)).toBeVisible();

  // 工具
  await page.getByRole('link', { name: '工具', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: '工具' })).toBeVisible();
  await selectWorkspace(page);
  await page.getByRole('button', { name: '打开' }).click();

  await page.getByLabel('地址模板').fill('https://api.example.com/orders/{id}');
  await page.getByLabel('风险等级').selectOption('R1');
  await page.getByRole('button', { name: '创建版本' }).click();
  await expect(page.getByText(/已创建版本 1/)).toBeVisible();

  await page.getByRole('button', { name: '执行测试' }).click();
  await expect(page.getByText(/SUCCEEDED/)).toBeVisible();
});
