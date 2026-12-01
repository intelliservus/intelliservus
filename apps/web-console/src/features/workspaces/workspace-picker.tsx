import { useState } from 'react';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useSession } from '@/app/session';
import { PageError, PageLoading } from '@/components/feedback/page-state';
import { useTenants } from '@/features/tenants/tenants-hooks';
import { useWorkspaces } from '@/features/workspaces/workspaces-hooks';

type WorkspacePickerProps = {
  value: string;
  onChange: (workspaceId: string) => void;
  onTenantChange?: (tenantId: string) => void;
};

export function WorkspacePicker({
  value,
  onChange,
  onTenantChange,
}: WorkspacePickerProps) {
  const session = useSession();
  if (session.status !== 'authenticated') {
    return null;
  }
  return session.scope === 'platform' ? (
    <PlatformWorkspacePicker
      value={value}
      onChange={onChange}
      onTenantChange={onTenantChange}
    />
  ) : (
    <TenantWorkspacePicker value={value} onChange={onChange} />
  );
}

function TenantWorkspacePicker({ value, onChange }: WorkspacePickerProps) {
  const api = useApi();
  const workspaces = useWorkspaces(api);

  if (workspaces.isPending) {
    return <PageLoading message="正在加载工作空间…" />;
  }
  if (workspaces.isError) {
    return (
      <PageError
        message={
          workspaces.error instanceof ApiError ? workspaces.error.message : '工作空间加载失败'
        }
        onRetry={() => void workspaces.refetch()}
      />
    );
  }

  return (
    <div className="space-y-1.5">
      <label className="text-sm font-medium" htmlFor="workspace-select">
        工作空间
      </label>
      <select
        id="workspace-select"
        className="h-9 w-full max-w-sm rounded-md border bg-background px-3 text-sm"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">请选择工作空间</option>
        {(workspaces.data ?? []).map((workspace) => (
          <option key={workspace.id} value={workspace.id}>
            {workspace.name}
          </option>
        ))}
      </select>
    </div>
  );
}

function PlatformWorkspacePicker({
  value,
  onChange,
  onTenantChange,
}: WorkspacePickerProps) {
  const api = useApi();
  const tenants = useTenants(api);
  const [tenantId, setTenantId] = useState('');
  const workspaces = useWorkspaces(api, tenantId || undefined, {
    enabled: Boolean(tenantId),
  });

  if (tenants.isPending) {
    return <PageLoading message="正在加载租户…" />;
  }
  if (tenants.isError) {
    return (
      <PageError
        message={tenants.error instanceof ApiError ? tenants.error.message : '租户加载失败'}
        onRetry={() => void tenants.refetch()}
      />
    );
  }

  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="space-y-1.5">
        <label className="text-sm font-medium" htmlFor="picker-tenant">
          租户
        </label>
        <select
          id="picker-tenant"
          className="h-9 w-full rounded-md border bg-background px-3 text-sm"
          value={tenantId}
          onChange={(event) => {
            setTenantId(event.target.value);
            onTenantChange?.(event.target.value);
            onChange('');
          }}
        >
          <option value="">请选择租户</option>
          {(tenants.data ?? []).map((tenant) => (
            <option key={tenant.id} value={tenant.id}>
              {tenant.name}
            </option>
          ))}
        </select>
      </div>

      <div className="space-y-1.5">
        <label className="text-sm font-medium" htmlFor="picker-workspace">
          工作空间
        </label>
        <select
          id="picker-workspace"
          className="h-9 w-full rounded-md border bg-background px-3 text-sm"
          value={value}
          disabled={!tenantId}
          onChange={(event) => onChange(event.target.value)}
        >
          <option value="">{tenantId ? '请选择工作空间' : '请先选择租户'}</option>
          {(workspaces.data ?? []).map((workspace) => (
            <option key={workspace.id} value={workspace.id}>
              {workspace.name}
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}
