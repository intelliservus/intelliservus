import { expect, test, type Page } from '@playwright/test';

const permissions = [
  'tenant:read',
  'workspace:read',
  'channel:read',
  'channel:manage',
  'agent:read',
  'agent:manage',
];

function errorBody(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 'e2e-trace' },
  };
}

async function mockConsoleApi(page: Page) {
  const channel = {
    id: 'c1',
    workspaceId: 'w1',
    inboxId: 'inbox-1',
    displayName: '售后渠道',
    status: 'active',
    defaultAgentId: null,
  };
  const agent = {
    id: 'a1',
    workspaceId: 'w1',
    name: 'Agent A',
    status: 'active',
    activeVersionId: null as string | null,
    draftSnapshot: {
      schema_version: 1,
      instructions: '你是客服',
      sop: '',
      autonomy: 'A0',
      model: { provider: 'anthropic', name: 'm', temperature: 0.2, max_tokens: 1024 },
      handoff_policy: { timeout_minutes: 30, offline_message: '' },
    },
  };
  const versions: Record<string, unknown>[] = [];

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
    if (path === '/api/v1/workspaces/w1/channels' && method === 'GET') {
      return route.fulfill({
        json: { data: { mapping: null, channels: [channel] }, meta: { request_id: 'r' } },
      });
    }
    if (path === '/api/v1/channels/c1' && method === 'PATCH') {
      const body = request.postDataJSON() as { display_name?: string; status?: string };
      if (body.display_name) {
        channel.displayName = body.display_name;
      }
      if (body.status === 'active' || body.status === 'disabled') {
        channel.status = body.status;
      }
      return route.fulfill({ json: { data: channel, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/workspaces/w1/agents' && method === 'GET') {
      return route.fulfill({ json: { data: [agent], meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/agents/a1' && method === 'GET') {
      return route.fulfill({ json: { data: agent, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/agents/a1' && method === 'PATCH') {
      const body = request.postDataJSON() as { instructions?: string };
      if (body.instructions) {
        agent.draftSnapshot.instructions = body.instructions;
      }
      return route.fulfill({ json: { data: agent, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/agents/a1/versions' && method === 'GET') {
      return route.fulfill({ json: { data: versions, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/agents/a1/versions' && method === 'POST') {
      const created = {
        id: 'v1',
        agentId: 'a1',
        versionNo: 1,
        snapshot: agent.draftSnapshot,
        checksum: 'sha256:v1',
        createdAt: '2026-11-30T10:00:00Z',
        active: false,
      };
      versions.push(created);
      return route.fulfill({ json: { data: created, meta: { request_id: 'r' } }, status: 201 });
    }
    if (path === '/api/v1/agents/a1/publish' && method === 'POST') {
      const version = versions[0];
      if (version) {
        version.active = true;
      }
      agent.activeVersionId = 'v1';
      return route.fulfill({
        json: {
          data: { agent, version: version ?? {} },
          meta: { request_id: 'r' },
        },
      });
    }

    return route.fulfill({ status: 404, json: errorBody('RESOURCE_NOT_FOUND') });
  });
}

test('登录后从页面配置渠道并发布 Agent 版本', async ({ page }) => {
  await mockConsoleApi(page);
  await page.goto('/');

  await page.getByLabel('邮箱').fill('admin@example.com');
  await page.getByLabel('密码').fill('password123');
  await page.getByRole('button', { name: '登录' }).click();
  await page.waitForURL((url) => !['/', '/login'].includes(url.pathname));

  // 渠道
  await page.getByRole('link', { name: 'Chatwoot 接入', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Chatwoot 接入' })).toBeVisible();
  await page.getByRole('button', { name: '切换范围' }).click();
  await page.getByLabel('租户').selectOption('t1');
  await expect(page.getByLabel('工作空间')).toBeEnabled();
  await page.getByLabel('工作空间').selectOption('w1');
  await expect(page.getByText('售后渠道')).toBeVisible();

  await page.getByRole('button', { name: '编辑' }).click();
  await page.getByLabel('渠道显示名称', { exact: true }).fill('新渠道名');
  await page.getByRole('button', { name: '保存' }).click();
  await expect(page.getByText('新渠道名')).toBeVisible();

  // Agent
  await page.getByRole('link', { name: 'AI 智能体', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'AI 智能体' })).toBeVisible();
  await page.getByRole('button', { name: '切换范围' }).click();
  await page.getByLabel('租户').selectOption('t1');
  await expect(page.getByLabel('工作空间')).toBeEnabled();
  await page.getByLabel('工作空间').selectOption('w1');
  await page.getByRole('link', { name: 'Agent A', exact: true }).click();

  await expect(page.getByLabel('Agent 指令')).toHaveValue('你是客服');
  await page.getByLabel('Agent 指令').fill('新指令');
  await page.getByRole('button', { name: '保存草稿' }).click();

  await page.getByRole('button', { name: '创建版本' }).click();
  await expect(page.getByText('历史')).toBeVisible();

  await page.getByRole('button', { name: '发布' }).click();
  await page.getByRole('dialog').getByRole('button', { name: '确认' }).click();
  await expect(page.getByText('生效中')).toBeVisible();
  await expect(page.getByRole('link', { name: '回到渠道' })).toBeVisible();
});
