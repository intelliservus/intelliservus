import { expect, test, type Page } from '@playwright/test';

const permissions = [
  'tenant:read',
  'workspace:read',
  'agent:read',
  'agent:manage',
];

function errorBody(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 'e2e-trace' },
  };
}

async function mockApi(page: Page) {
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
      knowledge_base_version_id: null as string | null,
      tool_version_ids: [] as string[],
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
    if (path === '/api/v1/workspaces/w1/agents' && method === 'GET') {
      return route.fulfill({ json: { data: [agent], meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/agents/a1' && method === 'GET') {
      return route.fulfill({ json: { data: agent, meta: { request_id: 'r' } } });
    }
    if (path === '/api/v1/agents/a1' && method === 'PATCH') {
      const body = request.postDataJSON() as {
        knowledge_base_version_id?: string | null;
        tool_version_ids?: string[];
      };
      if ('knowledge_base_version_id' in body) {
        agent.draftSnapshot.knowledge_base_version_id =
          body.knowledge_base_version_id ?? null;
      }
      if ('tool_version_ids' in body) {
        agent.draftSnapshot.tool_version_ids = body.tool_version_ids ?? [];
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
    if (path === '/api/v1/workspaces/w1/knowledge-bases' && method === 'GET') {
      return route.fulfill({
        json: {
          data: [{ id: 'k1', workspaceId: 'w1', name: '产品手册', status: 'active' }],
          meta: { request_id: 'r' },
        },
      });
    }
    if (path === '/api/v1/kb/k1/versions' && method === 'GET') {
      return route.fulfill({
        json: {
          data: [
            {
              id: 'kv1',
              knowledgeBaseId: 'k1',
              versionNo: 1,
              snapshot: {},
              publishedAt: '2026-11-30T10:00:00Z',
            },
          ],
          meta: { request_id: 'r' },
        },
      });
    }
    if (path === '/api/v1/workspaces/w1/tools' && method === 'GET') {
      return route.fulfill({
        json: {
          data: [{ id: 't1', workspaceId: 'w1', name: '订单工具', status: 'active' }],
          meta: { request_id: 'r' },
        },
      });
    }
    if (path === '/api/v1/tools/t1/versions' && method === 'GET') {
      return route.fulfill({
        json: {
          data: [
            {
              id: 'tv1',
              toolId: 't1',
              versionNo: 1,
              method: 'GET',
              urlTemplate: 'https://api.example.com/1',
              requestSchema: {},
              responseSchema: {},
              responseFields: [],
              riskLevel: 'R1',
              timeoutMs: 15000,
              checksum: 'sha256:1',
            },
          ],
          meta: { request_id: 'r' },
        },
      });
    }

    return route.fulfill({ status: 404, json: errorBody('RESOURCE_NOT_FOUND') });
  });
}

test('登录后绑定知识库/工具并创建版本', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');

  await page.getByLabel('邮箱').fill('admin@example.com');
  await page.getByLabel('密码').fill('password123');
  await page.getByRole('button', { name: '登录' }).click();
  await page.waitForURL((url) => !['/', '/login'].includes(url.pathname));

  await page.getByRole('link', { name: 'AI 智能体', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'AI 智能体' })).toBeVisible();
  await page.getByRole('button', { name: '切换范围' }).click();
  await page.getByLabel('租户').selectOption('t1');
  await expect(page.getByLabel('工作空间')).toBeEnabled();
  await page.getByLabel('工作空间').selectOption('w1');
  await page.getByRole('link', { name: 'Agent A', exact: true }).click();

  await expect(page.getByText('知识库与工具绑定')).toBeVisible();
  await page.getByLabel('绑定知识库', { exact: true }).selectOption('k1');
  await page.getByLabel('绑定知识库版本', { exact: true }).selectOption('kv1');
  await page.getByRole('checkbox', { name: /订单工具\s*v1/ }).check();
  await page.getByRole('button', { name: '保存绑定' }).click();
  await expect(page.getByText('绑定已保存')).toBeVisible();

  await page.getByRole('button', { name: '创建版本' }).click();
  await expect(page.getByText('历史')).toBeVisible();
});
