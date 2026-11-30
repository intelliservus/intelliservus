import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { SessionProvider, type SessionState } from '@/app/session';
import { KnowledgePage } from '@/features/knowledge/knowledge-page';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const manager: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '知识库管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['knowledge:read', 'knowledge:manage'],
};

const reader: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '只读用户' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['knowledge:read'],
};

function errorEnvelope(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 't1' },
  };
}

const kb = { id: 'k1', workspaceId: 'w1', name: '产品手册', status: 'active' };
const doc = {
  id: 'd1',
  knowledgeBaseId: 'k1',
  name: 'guide.md',
  sourceType: 'file',
  status: 'active',
  latestVersionNo: 1,
};

function renderKnowledge(session: SessionState) {
  server.use(
    http.get('*/api/v1/workspaces', () =>
      HttpResponse.json({
        data: [{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }],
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
          <MemoryRouter>
            <KnowledgePage />
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

async function selectWorkspace() {
  await waitFor(() => expect(screen.getByText('空间 A')).toBeDefined());
  await userEvent.selectOptions(screen.getByLabelText('工作空间'), 'w1');
}

describe('知识库页面', () => {
  it('展示知识库并创建', async () => {
    let bases = [kb];
    server.use(
      http.get('*/api/v1/workspaces/w1/knowledge-bases', () =>
        HttpResponse.json({ data: bases, meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/workspaces/w1/knowledge-bases', async ({ request }) => {
        const body = (await request.json()) as { name: string };
        const created = { ...kb, id: 'k2', name: body.name };
        bases = [...bases, created];
        return HttpResponse.json({ data: created, meta: { request_id: 'r2' } }, { status: 201 });
      }),
    );

    renderKnowledge(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('产品手册')).toBeDefined());

    await userEvent.type(screen.getByLabelText('知识库名称'), '新手册');
    await userEvent.click(screen.getByRole('button', { name: '创建知识库' }));

    await waitFor(() => expect(screen.getByText('新手册')).toBeDefined());
  });

  it('重名显示冲突错误', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/knowledge-bases', () =>
        HttpResponse.json({ data: [kb], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/workspaces/w1/knowledge-bases', () =>
        HttpResponse.json(errorEnvelope('RESOURCE_CONFLICT'), { status: 409 }),
      ),
    );

    renderKnowledge(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('产品手册')).toBeDefined());

    await userEvent.type(screen.getByLabelText('知识库名称'), '产品手册');
    await userEvent.click(screen.getByRole('button', { name: '创建知识库' }));

    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('测试错误'));
  });

  it('上传文件与 URL 摄取', async () => {
    let docs = [doc];
    let postCalls = 0;
    server.use(
      http.get('*/api/v1/workspaces/w1/knowledge-bases', () =>
        HttpResponse.json({ data: [kb], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/kb/k1/documents', () =>
        HttpResponse.json({ data: docs, meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/kb/k1/documents', () => {
        postCalls += 1;
        const created =
          postCalls === 1
            ? { ...doc, id: 'd2', name: 'upload.txt', sourceType: 'file' }
            : {
                ...doc,
                id: 'd3',
                name: 'https://example.com/a',
                sourceType: 'url',
              };
        docs = [...docs, created];
        return HttpResponse.json(
          { data: { document: created, jobId: 'job-1' }, meta: { request_id: 'r2' } },
          { status: 201 },
        );
      }),
    );

    renderKnowledge(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('产品手册')).toBeDefined());
    await userEvent.click(screen.getByRole('button', { name: '打开' }));
    await waitFor(() => expect(screen.getByText('guide.md')).toBeDefined());

    const file = new File(['hello'], 'upload.txt', { type: 'text/plain' });
    await userEvent.upload(screen.getByLabelText('选择文件'), file);
    expect((screen.getByRole('button', { name: '上传并摄取' }) as HTMLButtonElement).disabled).toBe(false);
    await userEvent.click(screen.getByRole('button', { name: '上传并摄取' }));
    await waitFor(() => expect(postCalls).toBe(1));
    await waitFor(() => expect(screen.getByText('upload.txt')).toBeDefined());

    await userEvent.type(screen.getByLabelText('文档 URL'), 'https://example.com/a');
    await userEvent.click(screen.getByRole('button', { name: '摄取 URL' }));
    await waitFor(() => expect(screen.getByText('https://example.com/a')).toBeDefined());
  });

  it('展开查看文档版本', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/knowledge-bases', () =>
        HttpResponse.json({ data: [kb], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/kb/k1/documents', () =>
        HttpResponse.json({ data: [doc], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/documents/d1/versions', () =>
        HttpResponse.json({
          data: [
            {
              id: 'v1',
              documentId: 'd1',
              versionNo: 1,
              checksum: 'sha256:v1',
              status: 'ready',
            },
          ],
          meta: { request_id: 'r' },
        }),
      ),
    );

    renderKnowledge(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('产品手册')).toBeDefined());
    await userEvent.click(screen.getByRole('button', { name: '打开' }));
    await waitFor(() => expect(screen.getByText('guide.md')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '版本' }));

    await waitFor(() => expect(screen.getByText('版本 1')).toBeDefined());
    expect(screen.getByText('ready')).toBeDefined();
  });

  it('发布需要确认，取消不发请求', async () => {
    let publishCalls = 0;
    server.use(
      http.get('*/api/v1/workspaces/w1/knowledge-bases', () =>
        HttpResponse.json({ data: [kb], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/kb/k1/documents', () =>
        HttpResponse.json({ data: [doc], meta: { request_id: 'r' } }),
      ),
      http.post('*/api/v1/kb/k1/publish', () => {
        publishCalls += 1;
        return HttpResponse.json({
          data: {
            id: 'kv1',
            knowledgeBaseId: 'k1',
            versionNo: 1,
            snapshot: {},
            publishedAt: '2026-11-30T10:00:00Z',
          },
          meta: { request_id: 'r' },
        });
      }),
    );

    renderKnowledge(manager);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('产品手册')).toBeDefined());
    await userEvent.click(screen.getByRole('button', { name: '打开' }));
    await waitFor(() => expect(screen.getByText('guide.md')).toBeDefined());

    await userEvent.click(screen.getByRole('button', { name: '发布知识库' }));
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: '取消' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(publishCalls).toBe(0);
  });

  it('只读用户看不到创建、上传与发布入口', async () => {
    server.use(
      http.get('*/api/v1/workspaces/w1/knowledge-bases', () =>
        HttpResponse.json({ data: [kb], meta: { request_id: 'r' } }),
      ),
      http.get('*/api/v1/kb/k1/documents', () =>
        HttpResponse.json({ data: [doc], meta: { request_id: 'r' } }),
      ),
    );

    renderKnowledge(reader);
    await selectWorkspace();
    await waitFor(() => expect(screen.getByText('产品手册')).toBeDefined());
    await userEvent.click(screen.getByRole('button', { name: '打开' }));
    await waitFor(() => expect(screen.getByText('guide.md')).toBeDefined());

    expect(screen.queryByRole('button', { name: '创建知识库' })).toBeNull();
    expect(screen.queryByRole('button', { name: '上传并摄取' })).toBeNull();
    expect(screen.queryByRole('button', { name: '发布知识库' })).toBeNull();
  });
});
