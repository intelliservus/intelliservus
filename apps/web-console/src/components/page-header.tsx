import type { ReactNode } from 'react';
import { Link, useLocation } from 'react-router';
import { appModules, moduleGroups } from '@/app/modules';
import { useOptionalScope } from '@/app/scope';

export function PageHeader({
  title,
  description,
  actions,
  backTo,
  backLabel = '返回',
  groupLabel,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  backTo?: string;
  backLabel?: string;
  groupLabel?: string;
}) {
  const location = useLocation();
  const scope = useOptionalScope();
  const path = location.pathname.replace(/^\/+/, '').split('/')[0] ?? '';
  const module = appModules.find((item) => item.path === path);
  const group = groupLabel ?? moduleGroups.find((item) => item.id === module?.group)?.label;

  return (
    <header className="space-y-1">
      {(group || backTo) && (
        <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
          {backTo && (
            <Link className="underline-offset-4 hover:underline" to={{ pathname: backTo, search: location.search }}>
              {backLabel}
            </Link>
          )}
          {backTo && group && <span aria-hidden="true">/</span>}
          {group && <span>{group}</span>}
        </div>
      )}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          {description && <p className="text-sm text-muted-foreground">{description}</p>}
          {scope && (scope.tenantName || scope.workspaceName) && (
            <p className="text-xs text-muted-foreground">
              当前范围：
              {[scope.tenantName, scope.workspaceName].filter(Boolean).join(' / ')}
            </p>
          )}
        </div>
        {actions && <div className="flex items-center gap-2">{actions}</div>}
      </div>
    </header>
  );
}
