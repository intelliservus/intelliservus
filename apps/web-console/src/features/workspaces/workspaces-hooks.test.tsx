import { type PropsWithChildren } from 'react';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { memberKeys, useUpdateMemberRole } from '@/features/members/members-hooks';
import {
  useCreateWorkspace,
  useWorkspaces,
  workspaceKeys,
} from '@/features/workspaces/workspaces-hooks';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function setup() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const client = createApiClient();
  const wrapper = ({ children }: PropsWithChildren) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
  return { queryClient, client, wrapper };
}

describe('工作空间与成员 hooks', () => {
  it('按 tenant_id 加载工作空间', async () => {
    let received: string | null = null;
    server.use(
      http.get('*/api/v1/workspaces', ({ request }) => {
        received = new URL(request.url).searchParams.get('tenant_id');
        return HttpResponse.json({
          data: [{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }],
          meta: { request_id: 'r1' },
        });
      }),
    );
    const { client, wrapper } = setup();

    const { result } = renderHook(() => useWorkspaces(client, 't1'), { wrapper });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(received).toBe('t1');
  });

  it('创建工作空间后使列表失效', async () => {
    server.use(
      http.post('*/api/v1/workspaces', () =>
        HttpResponse.json(
          { data: { id: 'w2', tenantId: 't1', name: '空间 B', status: 'active' }, meta: { request_id: 'r2' } },
          { status: 201 },
        ),
      ),
    );
    const { client, queryClient, wrapper } = setup();
    queryClient.setQueryData(workspaceKeys.list('t1'), []);
    const { result } = renderHook(() => useCreateWorkspace(client), { wrapper });

    await act(async () => {
      await result.current.mutateAsync({ input: { name: '空间 B' }, tenantId: 't1' });
    });

    expect(queryClient.getQueryState(workspaceKeys.list('t1'))?.isInvalidated).toBe(true);
  });

  it('修改成员角色后使成员列表失效', async () => {
    server.use(
      http.patch('*/api/v1/workspaces/w1/members/u1', () =>
        HttpResponse.json({
          data: { userId: 'u1', roleName: 'agent' },
          meta: { request_id: 'r3' },
        }),
      ),
    );
    const { client, queryClient, wrapper } = setup();
    queryClient.setQueryData(memberKeys.list('w1'), []);
    const { result } = renderHook(() => useUpdateMemberRole(client, 'w1'), { wrapper });

    await act(async () => {
      await result.current.mutateAsync({ userId: 'u1', role: 'agent' });
    });

    expect(queryClient.getQueryState(memberKeys.list('w1'))?.isInvalidated).toBe(true);
  });
});
