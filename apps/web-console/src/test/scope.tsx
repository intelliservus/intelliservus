import type { ReactNode } from 'react';
import { ScopeValueProvider, type ScopeState } from '@/app/scope';

export function createScope(overrides: Partial<ScopeState> = {}): ScopeState {
  return {
    status: 'ready',
    isPlatform: false,
    tenantId: 't1',
    workspaceId: 'w1',
    tenantName: '租户 A',
    workspaceName: '空间 A',
    tenantOptions: [{ id: 't1', name: '租户 A' }],
    workspaceOptions: [{ id: 'w1', name: '空间 A' }],
    tenantsLoading: false,
    workspacesLoading: false,
    error: null,
    setScope: () => {},
    ...overrides,
  };
}

export function ScopeTestProvider({
  value = createScope(),
  children,
}: {
  value?: ScopeState;
  children: ReactNode;
}) {
  return <ScopeValueProvider value={value}>{children}</ScopeValueProvider>;
}
