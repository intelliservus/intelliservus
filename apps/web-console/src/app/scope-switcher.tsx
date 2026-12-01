import { useScope } from '@/app/scope';
import { useSession } from '@/app/session';

export function ScopeSwitcher() {
  const session = useSession();
  const scope = useScope();

  if (session.status !== 'authenticated' || scope.status === 'unauthenticated') {
    return null;
  }

  const tenantSelect = scope.isPlatform ? (
    <label className="flex items-center gap-1.5 text-sm">
      <span className="text-muted-foreground">租户</span>
      <select
        aria-label="租户"
        className="h-8 min-w-36 rounded-md border bg-background px-2 text-sm"
        value={scope.tenantId ?? ''}
        disabled={scope.tenantsLoading}
        onChange={(event) =>
          scope.setScope({ tenantId: event.target.value, workspaceId: null })
        }
      >
        <option value="">{scope.tenantsLoading ? '正在加载…' : '请选择租户'}</option>
        {scope.tenantOptions.map((tenant) => (
          <option key={tenant.id} value={tenant.id}>
            {tenant.name}
          </option>
        ))}
      </select>
    </label>
  ) : null;

  return (
    <div className="flex items-center gap-3">
      {tenantSelect}
      <label className="flex items-center gap-1.5 text-sm">
        <span className="text-muted-foreground">工作空间</span>
        <select
          aria-label="工作空间"
          className="h-8 min-w-36 rounded-md border bg-background px-2 text-sm"
          value={scope.workspaceId ?? ''}
          disabled={!scope.tenantId || scope.workspacesLoading}
          onChange={(event) => scope.setScope({ workspaceId: event.target.value })}
        >
          <option value="">
            {!scope.tenantId
              ? '请先选择租户'
              : scope.workspacesLoading
                ? '正在加载…'
                : '请选择工作空间'}
          </option>
          {scope.workspaceOptions.map((workspace) => (
            <option key={workspace.id} value={workspace.id}>
              {workspace.name}
            </option>
          ))}
        </select>
      </label>
      {scope.status === 'invalid' && scope.error && (
        <span role="alert" className="text-xs text-destructive">
          {scope.error}
        </span>
      )}
    </div>
  );
}
