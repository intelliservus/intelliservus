import { expect, test, type Page } from '@playwright/test';

const permissions = ['model:read', 'model:manage', 'run:read', 'run:cancel'];

function errorBody(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 'e2e-trace' },
  };
}

async function mockApi(page: Page) {
  const providers = [
    {
      id: 'p1',
      name: 'anthropic-main',
      kind: 'anthropic',
      baseUrl: 'https://api.anthropic.com',
      apiKeyMask: '****1234',
      status: 'active',
      createdAt: '2026-11-30T10:00:00Z',
    },
  ];
  const configs: Record<string, unknown>[] = [];
  let runState = 'running';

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
    if (path === '/api/v1/model-providers' && method === 'GET') {
      return route.fulfill({ json: { data: providers, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/model-providers' && method === 'POST') {
      const body = request.postDataJSON() as {
        name: string;
        kind: 'anthropic' | 'openai';
        baseUrl: string;
      };
      const created = {
        id: 'p2',
        name: body.name,
        kind: body.kind,
        baseUrl: body.baseUrl,
        apiKeyMask: '****abcd',
        status: 'active',
        createdAt: '2026-11-30T10:00:00Z',
      };
      providers.push(created);
      return route.fulfill({ json: { data: created, meta: { request_id: 'r' } }, status: 201 });
    }
    if (path === '/api/v1/model-configs' && method === 'GET') {
      return route.fulfill({ json: { data: configs, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/model-configs' && method === 'POST') {
      const body = request.postDataJSON() as { name: string; modelName: string };
      const created = {
        id: 'c1',
        name: body.name,
        providerId: 'p1',
        modelName: body.modelName,
        temperature: 0.2,
        maxTokens: 1024,
        status: 'active',
        createdAt: '2026-11-30T10:00:00Z',
      };
      configs.push(created);
      return route.fulfill({ json: { data: created, meta: { request_id: 'r' } }, status: 201 });
    }
    if (path === '/api/v1/agent-runs/r1' && method === 'GET') {
      return route.fulfill({
        json: {
          data: {
            id: 'r1',
            workspaceId: 'w1',
            conversationId: 'c1',
            inputMessageId: 'm1',
            agentId: 'a1',
            agentVersionId: 'v1',
            state: runState,
            model: 'fake-model',
            inputTokens: 10,
            outputTokens: 20,
            traceId: 'trace-1',
          },
          meta: { request_id: 'r' },
        },
      });
    }
    if (path === '/api/v1/agent-runs/r1/trace' && method === 'GET') {
      return route.fulfill({
        json: {
          data: {
            runId: 'r1',
            traceId: 'trace-1',
            webhook: { deliveryId: 'd1' },
            message: { id: 'm1' },
            processing: [{ id: 'p1', type: 'agent_run' }],
            conversation: { id: 'c1', stateVersion: 3 },
            run: { state: runState },
            modelCalls: [{ id: 1, provider: 'anthropic' }],
            retrieval: { citations: [] },
            tools: [],
            delivery: null,
          },
          meta: { request_id: 'r' },
        },
      });
    }
    if (path === '/api/v1/agent-runs/r1/cancel' && method === 'POST') {
      runState = 'cancelled';
      return route.fulfill({ status: 204, body: '' });
    }

    return route.fulfill({ status: 404, json: errorBody('RESOURCE_NOT_FOUND') });
  });
}

test('登录后从页面创建模型配置并查询/取消 Run', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');

  await page.getByLabel('邮箱').fill('admin@example.com');
  await page.getByLabel('密码').fill('password123');
  await page.getByRole('button', { name: '登录' }).click();
  await page.waitForURL((url) => !['/', '/login'].includes(url.pathname));

  // 模型
  await page.getByRole('link', { name: '模型', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: '模型' })).toBeVisible();
  await expect(page.getByText('****1234')).toBeVisible();

  await page.getByLabel('供应商名称').fill('openai-main');
  await page.getByLabel('供应商类型').selectOption('openai');
  await page.getByLabel('Base URL').fill('https://api.openai.com');
  await page.getByLabel('API Key').fill('sk-secret');
  await page.getByRole('button', { name: '创建供应商' }).click();
  await expect(page.getByRole('cell', { name: 'openai-main' })).toBeVisible();
  await expect(page.getByText('sk-secret')).toHaveCount(0);

  await page.getByLabel('配置名称').fill('support');
  await page.getByLabel('模型名').fill('gpt-5');
  await page.getByRole('button', { name: '创建配置' }).click();
  await expect(page.getByText('support')).toBeVisible();

  // 运行
  await page.getByRole('link', { name: '运行', exact: true }).click();
  await page.getByLabel('Run ID').fill('r1');
  await page.getByRole('button', { name: '查看运行' }).click();

  await expect(page.getByRole('heading', { name: '运行详情' })).toBeVisible();
  await expect(page.getByText('Webhook')).toBeVisible();
  await expect(page.getByText('模型调用')).toBeVisible();

  await page.getByRole('button', { name: '取消运行' }).click();
  await page.getByRole('dialog').getByRole('button', { name: '取消运行' }).click();
  await expect(page.getByText('cancelled').first()).toBeVisible();
  await expect(page.getByRole('button', { name: '取消运行' })).toHaveCount(0);
});
