import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { createApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { SessionProvider, type SessionState } from '@/app/session';
import { WorkspacePicker } from '@/features/workspaces/workspace-picker';

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const platform: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '平台管理员' },
  scope: 'platform',
  tenantId: null,
  permissions: ['channel:read', 'agent:read'],
};

const tenantUser: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '租户管理员' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: ['channel:read', 'agent:read'],
};

function renderPicker(session: SessionState) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const onChange = vi.fn();
  render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={createApiClient()}>
        <SessionProvider value={session}>
          <WorkspacePicker value="" onChange={onChange} />
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
  return { onChange };
}

describe('工作空间选择器', () => {
  it('平台管理员先选租户，再加载该租户的工作空间', async () => {
    let receivedTenant: string | null = null;
    server.use(
      http.get('*/api/v1/tenants', () =>
        HttpResponse.json({
          data: [{ id: 't1', name: '租户 A', status: 'active' }],
          meta: { request_id: 'r' },
        }),
      ),
      http.get('*/api/v1/workspaces', ({ request }) => {
        receivedTenant = new URL(request.url).searchParams.get('tenant_id');
        return HttpResponse.json({
          data: [{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }],
          meta: { request_id: 'r' },
        });
      }),
    );
    const { onChange } = renderPicker(platform);

    await waitFor(() => expect(screen.getByLabelText('租户')).toBeDefined());
    expect((screen.getByLabelText('工作空间') as HTMLSelectElement).disabled).toBe(true);

    await userEvent.selectOptions(screen.getByLabelText('租户'), 't1');
    await waitFor(() => expect(screen.getByText('空间 A')).toBeDefined());
    expect(receivedTenant).toBe('t1');

    await userEvent.selectOptions(screen.getByLabelText('工作空间'), 'w1');
    expect(onChange).toHaveBeenCalledWith('w1');
  });

  it('租户管理员只选择本租户工作空间', async () => {
    server.use(
      http.get('*/api/v1/workspaces', ({ request }) => {
        expect(new URL(request.url).searchParams.get('tenant_id')).toBeNull();
        return HttpResponse.json({
          data: [{ id: 'w1', tenantId: 't1', name: '空间 A', status: 'active' }],
          meta: { request_id: 'r' },
        });
      }),
    );
    const { onChange } = renderPicker(tenantUser);

    await waitFor(() => expect(screen.getByText('空间 A')).toBeDefined());
    expect(screen.queryByLabelText('租户')).toBeNull();

    await userEvent.selectOptions(screen.getByLabelText('工作空间'), 'w1');
    expect(onChange).toHaveBeenCalledWith('w1');
  });
});
