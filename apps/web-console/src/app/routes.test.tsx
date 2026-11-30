import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import type { ApiClient } from '@/api/client';
import { ApiProvider } from '@/api/api-context';
import { AppRoutes } from '@/app/routes';
import { appModules } from '@/app/modules';
import { SessionProvider, type SessionState } from '@/app/session';

vi.mock('@/features/auth/auth-context', () => ({
  useAuth: () => ({
    session: { status: 'anonymous' as const },
    login: vi.fn(),
    logout: vi.fn(),
    api: {},
  }),
  useOptionalAuth: () => null,
}));

const api = {
  request: vi.fn(),
  get: vi.fn().mockResolvedValue([]),
  post: vi.fn(),
  patch: vi.fn(),
  put: vi.fn(),
  delete: vi.fn(),
} as unknown as ApiClient;

const session: SessionState = {
  status: 'authenticated',
  user: { id: 'u1', displayName: '测试用户' },
  scope: 'platform',
  tenantId: null,
  permissions: appModules.map((module) => module.permission),
};

const anonymous: SessionState = { status: 'anonymous' };

const noPermissions: SessionState = {
  status: 'authenticated',
  user: { id: 'u2', displayName: '只读用户' },
  scope: 'tenant',
  tenantId: 't1',
  permissions: [],
};

function renderAt(path: string, state: SessionState = session) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider client={api}>
        <SessionProvider value={state}>
          <MemoryRouter initialEntries={[path]}>
            <AppRoutes />
          </MemoryRouter>
        </SessionProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

describe('空壳路由', () => {
  it.each(appModules.map((module) => [`/${module.path}`, module.title] as const))(
    '%s 渲染页面标题',
    (path, title) => {
      renderAt(path);

      expect(screen.getByRole('heading', { level: 1, name: title })).toBeDefined();
    },
  );

  it('未知路径渲染兜底页', () => {
    renderAt('/not-exists');

    expect(screen.getByRole('heading', { level: 1, name: '页面不存在' })).toBeDefined();
  });

  it('根路径重定向到工作台', () => {
    renderAt('/');

    expect(screen.getByRole('heading', { level: 1, name: '工作台' })).toBeDefined();
  });
});

describe('租户与工作空间的页面权限', () => {
  it('有权限时渲染租户页面', () => {
    renderAt('/tenants');

    expect(screen.getByRole('heading', { level: 1, name: '租户' })).toBeDefined();
  });

  it('无权限时不渲染租户业务内容', () => {
    renderAt('/tenants', noPermissions);

    expect(screen.getByRole('heading', { level: 1, name: '无权访问' })).toBeDefined();
    expect(screen.queryByRole('heading', { level: 1, name: '租户' })).toBeNull();
  });

  it('未登录访问工作空间跳转登录页', () => {
    renderAt('/workspaces', anonymous);

    expect(screen.getByRole('heading', { level: 1, name: '登录控制台' })).toBeDefined();
    expect(screen.queryByRole('heading', { level: 1, name: '工作空间' })).toBeNull();
  });
});
