import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router';
import { ScopeProvider } from '@/app/scope';
import { ScopeBreadcrumb } from '@/app/scope-switcher';
import { appModules, moduleGroups } from '@/app/modules';
import { ModuleIcon } from '@/app/module-icons';
import { useSession } from '@/app/session';
import { Button } from '@/components/ui/button';
import { useOptionalAuth } from '@/features/auth/auth-context';
import { cn } from '@/lib/utils';

export function AppLayout() {
  return (
    <ScopeProvider>
      <AppShell />
    </ScopeProvider>
  );
}

function AppShell() {
  const session = useSession();
  const auth = useOptionalAuth();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);
  const permissions =
    session.status === 'authenticated' ? session.permissions : [];

  const groups = moduleGroups
    .map((group) => ({
      ...group,
      items: appModules.filter(
        (item) =>
          !item.hidden &&
          item.group === group.id &&
          permissions.includes(item.permission),
      ),
    }))
    .filter((group) => group.items.length > 0);

  return (
    <div className="flex min-h-svh bg-background">
      <aside
        className={`flex shrink-0 flex-col border-r bg-muted/30 transition-[width] ${
          collapsed ? 'w-16' : 'w-60'
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b px-3 text-sm font-semibold">
          {!collapsed && <span className="px-2">AI 客服控制台</span>}
          <button
            type="button"
            aria-label={collapsed ? '展开导航' : '收起导航'}
            className="rounded-md px-2 py-1 text-muted-foreground hover:bg-accent"
            onClick={() => setCollapsed((value) => !value)}
          >
            {collapsed ? '»' : '«'}
          </button>
        </div>
        <nav className="flex-1 space-y-4 overflow-y-auto p-3" aria-label="主导航">
          {groups.map((group) => (
            <section key={group.id} className="space-y-1">
              {!collapsed && (
                <p className="px-3 text-xs font-medium text-muted-foreground">
                  {group.label}
                </p>
              )}
              {group.items.map((item) => (
                <NavLink
                  key={item.path}
                  to={{ pathname: `/${item.path}`, search: location.search }}
                  title={item.title}
                  className={({ isActive }) =>
                    cn(
                      'flex items-center gap-2 rounded-md py-2 text-sm transition-colors',
                      collapsed ? 'justify-center px-2' : 'px-3',
                      isActive
                        ? 'bg-primary text-primary-foreground'
                        : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground',
                    )
                  }
                >
                  <ModuleIcon path={item.path} className="size-4 shrink-0" />
                  {!collapsed && <span className="truncate">{item.title}</span>}
                </NavLink>
              ))}
            </section>
          ))}
        </nav>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between gap-4 border-b px-6">
          <ScopeBreadcrumb />
          <div className="flex items-center gap-3">
            {session.status === 'authenticated' && (
              <span className="text-sm">{session.user.displayName}</span>
            )}
            {auth && session.status === 'authenticated' && (
              <Button variant="outline" size="sm" onClick={() => void auth.logout()}>
                登出
              </Button>
            )}
          </div>
        </header>
        <main className="flex-1 p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
