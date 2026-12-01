import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  type ReactNode,
} from 'react';
import { useSearchParams } from 'react-router';
import { useApi } from '@/api/api-context';
import { ApiError } from '@/api/errors';
import { useSession } from '@/app/session';
import { useTenants } from '@/features/tenants/tenants-hooks';
import { useWorkspaces } from '@/features/workspaces/workspaces-hooks';

export type ScopeOption = { id: string; name: string };

export type ScopeState = {
  status: 'unauthenticated' | 'loading' | 'invalid' | 'ready';
  isPlatform: boolean;
  tenantId: string | null;
  workspaceId: string | null;
  tenantName: string | null;
  workspaceName: string | null;
  tenantOptions: ScopeOption[];
  workspaceOptions: ScopeOption[];
  tenantsLoading: boolean;
  workspacesLoading: boolean;
  error: string | null;
  setScope: (next: { tenantId?: string | null; workspaceId?: string | null }) => void;
};

const ScopeContext = createContext<ScopeState | null>(null);

function messageOf(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

export function ScopeProvider({ children }: { children: ReactNode }) {
  const api = useApi();
  const session = useSession();
  const [searchParams, setSearchParams] = useSearchParams();

  const authenticated = session.status === 'authenticated';
  const isPlatform = authenticated && session.scope === 'platform';
  const tenantParam = searchParams.get('tenant')?.trim() ?? '';
  const workspaceParam = searchParams.get('workspace')?.trim() ?? '';
  const sessionTenant = authenticated && !isPlatform ? (session.tenantId ?? '') : '';
  const tenantId = isPlatform ? tenantParam || null : sessionTenant || null;

  const tenants = useTenants(api, { enabled: authenticated && isPlatform });
  const workspaces = useWorkspaces(
    api,
    isPlatform ? tenantParam || undefined : undefined,
    { enabled: authenticated && (isPlatform ? Boolean(tenantParam) : true) },
  );

  const setScope = useCallback(
    (next: { tenantId?: string | null; workspaceId?: string | null }) => {
      const updated = new URLSearchParams(searchParams);
      let tenantChanged = false;
      if (next.tenantId !== undefined) {
        const value = next.tenantId?.trim() ?? '';
        if (value) {
          updated.set('tenant', value);
        } else {
          updated.delete('tenant');
        }
        tenantChanged = value !== (tenantParam ?? '');
      }
      if (next.workspaceId !== undefined) {
        const value = next.workspaceId?.trim() ?? '';
        if (value) {
          updated.set('workspace', value);
        } else {
          updated.delete('workspace');
        }
      } else if (tenantChanged) {
        updated.delete('workspace');
      }
      setSearchParams(updated);
    },
    [searchParams, setSearchParams, tenantParam],
  );

  const value = useMemo<ScopeState>(() => {
    const tenantOptions = (tenants.data ?? []).map((tenant) => ({
      id: tenant.id,
      name: tenant.name,
    }));
    const workspaceOptions = (workspaces.data ?? []).map((workspace) => ({
      id: workspace.id,
      name: workspace.name,
    }));

    if (!authenticated) {
      return {
        status: 'unauthenticated',
        isPlatform: false,
        tenantId: null,
        workspaceId: null,
        tenantName: null,
        workspaceName: null,
        tenantOptions: [],
        workspaceOptions: [],
        tenantsLoading: false,
        workspacesLoading: false,
        error: null,
        setScope,
      };
    }

    let status: ScopeState['status'] = 'ready';
    let error: string | null = null;

    if (isPlatform) {
      if (tenants.isPending) {
        status = 'loading';
      } else if (tenants.isError) {
        status = 'invalid';
        error = messageOf(tenants.error, '租户加载失败');
      } else if (tenantParam && tenants.data && !tenantOptions.some((t) => t.id === tenantParam)) {
        status = 'invalid';
        error = '租户不存在或不可访问';
      } else if (tenantParam && workspaces.isPending) {
        status = 'loading';
      } else if (tenantParam && workspaces.isError) {
        status = 'invalid';
        error = messageOf(workspaces.error, '工作空间加载失败');
      }
    } else if (!sessionTenant) {
      status = 'invalid';
      error = '当前账号没有可用的租户范围';
    } else if (workspaces.isPending) {
      status = 'loading';
    } else if (workspaces.isError) {
      status = 'invalid';
      error = messageOf(workspaces.error, '工作空间加载失败');
    }

    if (
      workspaceParam &&
      status !== 'invalid' &&
      !workspaces.isPending &&
      !workspaces.isError &&
      !workspaceOptions.some((w) => w.id === workspaceParam)
    ) {
      status = 'invalid';
      error = '工作空间不存在或不可访问';
    }

    const workspaceId =
      workspaceParam && workspaceOptions.some((w) => w.id === workspaceParam)
        ? workspaceParam
        : null;
    const workspaceName =
      workspaceOptions.find((w) => w.id === workspaceId)?.name ?? null;
    const tenantName = tenantOptions.find((t) => t.id === tenantId)?.name ?? null;

    return {
      status,
      isPlatform,
      tenantId,
      workspaceId,
      tenantName,
      workspaceName,
      tenantOptions,
      workspaceOptions,
      tenantsLoading: tenants.isPending,
      workspacesLoading: workspaces.isPending,
      error,
      setScope,
    };
  }, [
    authenticated,
    isPlatform,
    sessionTenant,
    tenantParam,
    workspaceParam,
    tenantId,
    tenants.data,
    tenants.isPending,
    tenants.isError,
    tenants.error,
    workspaces.data,
    workspaces.isPending,
    workspaces.isError,
    workspaces.error,
    setScope,
  ]);

  return <ScopeContext.Provider value={value}>{children}</ScopeContext.Provider>;
}

export function ScopeValueProvider({
  value,
  children,
}: {
  value: ScopeState;
  children: ReactNode;
}) {
  return <ScopeContext.Provider value={value}>{children}</ScopeContext.Provider>;
}

export function useOptionalScope(): ScopeState | null {
  return useContext(ScopeContext);
}

export function useScope(): ScopeState {
  const value = useContext(ScopeContext);
  if (!value) {
    throw new Error('useScope 必须在 ScopeProvider 内使用');
  }
  return value;
}
