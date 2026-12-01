import { useEffect, useRef, useState } from 'react';
import { useScope } from '@/app/scope';
import { useSession } from '@/app/session';

export function ScopeBreadcrumb() {
  const session = useSession();
  const scope = useScope();
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    const onPointerDown = (event: MouseEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open]);

  if (session.status !== 'authenticated' || scope.status === 'unauthenticated') {
    return null;
  }

  const tenantLabel = scope.isPlatform
    ? (scope.tenantName ?? '未选择租户')
    : '本租户';
  const workspaceLabel = scope.workspaceName ?? '未选择工作空间';
  const switching = scope.tenantsLoading || scope.workspacesLoading;
  const invalid = scope.status === 'invalid';

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        aria-label="切换范围"
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-busy={switching}
        className={`flex h-8 items-center gap-1.5 rounded-md border px-2.5 text-sm ${
          invalid ? 'border-destructive/40 text-destructive' : 'hover:bg-accent'
        }`}
        onClick={() => setOpen((value) => !value)}
      >
        <span className="text-muted-foreground">{tenantLabel}</span>
        <span aria-hidden="true" className="text-muted-foreground">
          &gt;
        </span>
        <span className="font-medium">{workspaceLabel}</span>
        <span aria-hidden="true" className="text-muted-foreground">
          {switching ? '…' : '▾'}
        </span>
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="切换范围"
          className="absolute left-0 top-10 z-50 w-80 space-y-3 rounded-lg border bg-card p-4 shadow-lg"
        >
          <p className="text-xs text-muted-foreground">
            切换后保留当前页面；租户变化会清空工作空间。
          </p>
          {scope.isPlatform && (
            <label className="block space-y-1 text-sm">
              <span className="text-muted-foreground">租户</span>
              <select
                aria-label="租户"
                className="h-9 w-full rounded-md border bg-background px-2 text-sm"
                value={scope.tenantId ?? ''}
                disabled={scope.tenantsLoading}
                onChange={(event) =>
                  scope.setScope({ tenantId: event.target.value, workspaceId: null })
                }
              >
                <option value="">
                  {scope.tenantsLoading ? '正在加载…' : '请选择租户'}
                </option>
                {scope.tenantOptions.map((tenant) => (
                  <option key={tenant.id} value={tenant.id}>
                    {tenant.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="block space-y-1 text-sm">
            <span className="text-muted-foreground">工作空间</span>
            <select
              aria-label="工作空间"
              className="h-9 w-full rounded-md border bg-background px-2 text-sm"
              value={scope.workspaceId ?? ''}
              disabled={!scope.tenantId || scope.workspacesLoading}
              onChange={(event) => {
                scope.setScope({ workspaceId: event.target.value });
                setOpen(false);
              }}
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
            <p role="alert" className="text-xs text-destructive">
              {scope.error}
            </p>
          )}
          <div className="flex justify-end">
            <button
              type="button"
              className="text-xs text-muted-foreground underline-offset-4 hover:underline"
              onClick={() => setOpen(false)}
            >
              完成
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
