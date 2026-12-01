import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { SessionProvider, type SessionState } from '@/app/session';
import { AgentDetailPage } from '@/features/agents/agent-detail-page';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const manager: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: 'Agent 管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['agent:read', 'agent:manage'],
};

const reader: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '只读用户' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['agent:read'],
};

function errorEnvelope(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 't1' },
  };
}

function agent(overrides: Record<string, unknown> = {}) {
  return {
    id: 'a1',
    workspaceId: 'w1',
    name: 'Agent A',
    status: 'active',
    activeVersionId: null,
    draftSnapshot: {
      schema_version: 1,
      instructions: '你是客服',
      sop: '',
      autonomy: 'A0',
      model: { provider: 'anthropic', name: 'm', temperature: 0.2, max_tokens: 1024 },
      handoff_policy: { timeout_minutes: 30, offline_message: '' },
      knowledge_base_version_id: 'kv1',
      tool_version_ids: ['tv1'],
    },
    ...overrides,
  };
}

function setupHandlers() {
  server.use(
    http.get('*/api/v1/agents/a1', () =>
      HttpResponse.json({ data: agent(), meta: { request_id: 'r' } }),
    ),
    http.get('*/api/v1/agents/a1/versions', () =>
      HttpResponse.json({ data: [], meta: { request_id: 'r' } }),
    ),
    http.get('*/api/v1/workspaces/w1/knowledge-bases', () =>
      HttpResponse.json({
        data: [{ id: 'k1', workspaceId: 'w1', name: '产品手册', status: 'active' }],
        meta: { request_id: 'r' },
      }),
    ),
    http.get('*/api/v1/kb/k1/versions', () =>
      HttpResponse.json({
        data: [
          {
            id: 'kv1',
            knowledgeBaseId: 'k1',
            versionNo: 1,
            snapshot: {},
            publishedAt: '2026-11-30T10:00:00Z',
          },
          {
            id: 'kv2',
            knowledgeBaseId: 'k1',
            versionNo: 2,
            snapshot: {},
            publishedAt: '2026-11-30T11:00:00Z',
          },
        ],
        meta: { request_id: 'r' },
      }),
    ),
    http.get('*/api/v1/workspaces/w1/tools', () =>
      HttpResponse.json({
        data: [{ id: 't1', workspaceId: 'w1', name: '订单工具', status: 'active' }],
        meta: { request_id: 'r' },
      }),
    ),
    http.get('*/api/v1/tools/t1/versions', () =>
      HttpResponse.json({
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
          {
            id: 'tv2',
            toolId: 't1',
            versionNo: 2,
            method: 'GET',
            urlTemplate: 'https://api.example.com/2',
            requestSchema: {},
            responseSchema: {},
            responseFields: [],
            riskLevel: 'R2',
            timeoutMs: 15000,
            checksum: 'sha256:2',
          },
        ],
        meta: { request_id: 'r' },
      }),
    ),
  );
}

function renderDetail(session: SessionState = manager) {
  server.use(
    http.get('*/api/v1/workspaces/w1/channels', () =>
      HttpResponse.json({
        data: { mapping: null, channels: [] },
        meta: { request_id: 'r' },
      }),
    ),
  );
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={createApiClient()}>
        <SessionProvider value={session}>
          <MemoryRouter initialEntries={['/agents/a1']}>
            <Routes>
              <Route path="/agents/:agentId" element={<AgentDetailPage />} />
            </Routes>
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

describe('Agent 知识库/工具绑定', () => {
  it('展示当前绑定', async () => {
    setupHandlers();
    renderDetail();

    await waitFor(() => expect(screen.getByText('当前：kv1')).toBeDefined());
    await waitFor(() =>
      expect(
        (screen.getByRole('checkbox', { name: /订单工具\s*v1/ }) as HTMLInputElement).checked,
      ).toBe(true),
    );
    expect(
      (screen.getByRole('checkbox', { name: /订单工具\s*v2/ }) as HTMLInputElement).checked,
    ).toBe(false);
  });

  it('选择知识库版本与工具版本并保存', async () => {
    setupHandlers();
    let body: Record<string, unknown> | null = null;
    server.use(
      http.patch('*/api/v1/agents/a1', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ data: agent(), meta: { request_id: 'r2' } });
      }),
    );
    renderDetail();

    await waitFor(() => expect(screen.getByLabelText('绑定知识库')).toBeDefined());
    await waitFor(() => expect(screen.getByRole('option', { name: '产品手册' })).toBeDefined());
    await userEvent.selectOptions(screen.getByLabelText('绑定知识库'), 'k1');
    await waitFor(() => expect(screen.getByText(/v2 ·/)).toBeDefined());
    await userEvent.selectOptions(screen.getByLabelText('绑定知识库版本'), 'kv2');
    await userEvent.click(screen.getByRole('checkbox', { name: /订单工具\s*v2/ }));
    await userEvent.click(screen.getByRole('button', { name: '保存绑定' }));

    await waitFor(() => expect(body).not.toBeNull());
    expect(body).toMatchObject({
      knowledge_base_version_id: 'kv2',
      tool_version_ids: ['tv1', 'tv2'],
    });
    await waitFor(() => expect(screen.getByText('绑定已保存')).toBeDefined());
  });

  it('清空绑定后提交 null 与空数组', async () => {
    setupHandlers();
    let body: Record<string, unknown> | null = null;
    server.use(
      http.patch('*/api/v1/agents/a1', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ data: agent(), meta: { request_id: 'r2' } });
      }),
    );
    renderDetail();

    await waitFor(() => expect(screen.getByLabelText('绑定知识库')).toBeDefined());
    await waitFor(() => expect(screen.getByRole('option', { name: '产品手册' })).toBeDefined());
    await userEvent.selectOptions(screen.getByLabelText('绑定知识库'), 'k1');
    await waitFor(() => expect(screen.getByLabelText('绑定知识库版本')).toBeDefined());
    await userEvent.selectOptions(screen.getByLabelText('绑定知识库版本'), '');
    await userEvent.click(screen.getByRole('checkbox', { name: /订单工具\s*v1/ }));
    await userEvent.click(screen.getByRole('button', { name: '保存绑定' }));

    await waitFor(() => expect(body).not.toBeNull());
    expect(body).toMatchObject({
      knowledge_base_version_id: null,
      tool_version_ids: [],
    });
  });

  it('保存失败显示错误并保留选择', async () => {
    setupHandlers();
    server.use(
      http.patch('*/api/v1/agents/a1', () =>
        HttpResponse.json(errorEnvelope('PARAM_INVALID'), { status: 400 }),
      ),
    );
    renderDetail();

    await waitFor(() => expect(screen.getByLabelText('绑定知识库')).toBeDefined());
    await waitFor(() => expect(screen.getByRole('option', { name: '产品手册' })).toBeDefined());
    await userEvent.selectOptions(screen.getByLabelText('绑定知识库'), 'k1');
    await waitFor(() => expect(screen.getByText(/v2 ·/)).toBeDefined());
    await userEvent.selectOptions(screen.getByLabelText('绑定知识库版本'), 'kv2');
    await userEvent.click(screen.getByRole('button', { name: '保存绑定' }));

    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('测试错误'));
    expect(
      (screen.getByLabelText('绑定知识库版本') as HTMLSelectElement).value,
    ).toBe('kv2');
  });

  it('只读用户只展示当前绑定', async () => {
    setupHandlers();
    renderDetail(reader);

    await waitFor(() => expect(screen.getByText('当前：kv1')).toBeDefined());
    expect(screen.queryByRole('button', { name: '保存绑定' })).toBeNull();
    expect(screen.queryByLabelText('绑定知识库')).toBeNull();
    expect(screen.getByText('tv1')).toBeDefined();
  });
});
