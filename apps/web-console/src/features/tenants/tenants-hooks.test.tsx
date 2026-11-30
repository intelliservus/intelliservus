import { type PropsWithChildren } from 'react';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiError } from '@/api/errors';
import {
  tenantKeys,
  useCreateTenant,
  useTenant,
  useTenants,
} from '@/features/tenants/tenants-hooks';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function errorEnvelope(code: string) {
  return {
    error: { code, message: '测试错误', details: {}, retryable: false, trace_id: 't1' },
  };
}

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

describe('租户 hooks', () => {
  it('成功加载租户列表', async () => {
    server.use(
      http.get('*/api/v1/tenants', () =>
        HttpResponse.json({
          data: [{ id: 't1', name: '租户 A', status: 'active' }],
          meta: { request_id: 'r1' },
        }),
      ),
    );
    const { client, wrapper } = setup();

    const { result } = renderHook(() => useTenants(client), { wrapper });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toEqual([{ id: 't1', name: '租户 A', status: 'active' }]);
  });

  it('404 转换为 ApiError', async () => {
    server.use(
      http.get('*/api/v1/tenants/missing', () =>
        HttpResponse.json(errorEnvelope('RESOURCE_NOT_FOUND'), { status: 404 }),
      ),
    );
    const { client, wrapper } = setup();

    const { result } = renderHook(() => useTenant(client, 'missing'), { wrapper });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.error).toBeInstanceOf(ApiError);
    expect((result.current.error as ApiError).code).toBe('RESOURCE_NOT_FOUND');
  });

  it('403 转换为 ApiError', async () => {
    server.use(
      http.get('*/api/v1/tenants', () =>
        HttpResponse.json(errorEnvelope('AUTH_FORBIDDEN'), { status: 403 }),
      ),
    );
    const { client, wrapper } = setup();

    const { result } = renderHook(() => useTenants(client), { wrapper });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as ApiError).code).toBe('AUTH_FORBIDDEN');
  });

  it('创建成功后使租户查询失效', async () => {
    server.use(
      http.post('*/api/v1/tenants', () =>
        HttpResponse.json(
          { data: { id: 't2', name: '租户 B', status: 'active' }, meta: { request_id: 'r2' } },
          { status: 201 },
        ),
      ),
    );
    const { client, queryClient, wrapper } = setup();
    queryClient.setQueryData(tenantKeys.all, []);
    const { result } = renderHook(() => useCreateTenant(client), { wrapper });

    await act(async () => {
      await result.current.mutateAsync({ name: '租户 B' });
    });

    expect(queryClient.getQueryState(tenantKeys.all)?.isInvalidated).toBe(true);
  });
});
