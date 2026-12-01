import { NavLink, Outlet, useLocation } from 'react-router';
import { ScopeProvider } from '@/app/scope';
import { ScopeSwitcher } from '@/app/scope-switcher';
import { appModules, moduleGroups } from '@/app/modules';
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
  const permissions =
    session.status === 'authenticated' ? session.permissions : [];

  const groups = moduleGroups
    .map((group) => ({
      ...group,
      items: appModules.filter(
        (item) => item.group === group.id && permissions.includes(item.permission),
      ),
    }))
    .filter((group) => group.items.length > 0);

  return (
    <div className="flex min-h-svh bg-background">
      <aside className="flex w-60 shrink-0 flex-col border-r bg-muted/30">
        <div className="flex h-14 items-center border-b px-6 text-sm font-semibold">
          AI 客服控制台
        </div>
        <nav className="flex-1 space-y-4 overflow-y-auto p-3" aria-label="主导航">
          {groups.map((group) => (
            <section key={group.id} className="space-y-1">
              <p className="px-3 text-xs font-medium text-muted-foreground">{group.label}</p>
              {group.items.map((item) => (
                <NavLink
                  key={item.path}
                  to={{ pathname: `/${item.path}`, search: location.search }}
                  className={({ isActive }) =>
                    cn(
                      'block rounded-md px-3 py-2 text-sm transition-colors',
                      isActive
                        ? 'bg-primary text-primary-foreground'
                        : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground',
                    )
                  }
                >
                  {item.title}
                </NavLink>
              ))}
            </section>
          ))}
        </nav>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between gap-4 border-b px-6">
          <ScopeSwitcher />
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
