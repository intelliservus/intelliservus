import { type ReactNode } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router';
import { AppLayout } from '@/app/layout';
import { appModules, resolveHomePath } from '@/app/modules';
import { ModulePlaceholder } from '@/app/placeholder';
import { RequirePermission } from '@/app/require-permission';
import { useSession } from '@/app/session';
import { LoginPage } from '@/features/auth/login-page';
import { AgentDetailPage } from '@/features/agents/agent-detail-page';
import { AgentsPage } from '@/features/agents/agents-page';
import { AuditPage } from '@/features/audit/audit-page';
import { ChannelsPage } from '@/features/channels/channels-page';
import { CollaborationPage } from '@/features/collaboration/collaboration-page';
import { IdentityPage } from '@/features/identity/identity-page';
import { KnowledgePage } from '@/features/knowledge/knowledge-page';
import { ModelsPage } from '@/features/models/models-page';
import { OverviewPage } from '@/features/overview/overview-page';
import { QueuesPage } from '@/features/queues/queues-page';
import { RunDetailPage } from '@/features/runs/run-detail-page';
import { RunsPage } from '@/features/runs/runs-page';
import { TenantDetailPage } from '@/features/tenants/tenant-detail-page';
import { TenantsPage } from '@/features/tenants/tenants-page';
import { ToolsPage } from '@/features/tools/tools-page';
import { MembersPage } from '@/features/workspaces/members-page';
import { WorkspaceDetailPage } from '@/features/workspaces/workspace-detail-page';
import { WorkspacesPage } from '@/features/workspaces/workspaces-page';

const modulePages: Record<string, ReactNode> = {
  overview: <OverviewPage />,
  queues: <QueuesPage />,
  tenants: <TenantsPage />,
  workspaces: <WorkspacesPage />,
  channels: <ChannelsPage />,
  agents: <AgentsPage />,
  identity: <IdentityPage />,
  collaboration: <CollaborationPage />,
  knowledge: <KnowledgePage />,
  tools: <ToolsPage />,
  models: <ModelsPage />,
  runs: <RunsPage />,
  audit: <AuditPage />,
};

function HomeRedirect() {
  const session = useSession();
  const location = useLocation();
  if (session.status === 'loading') {
    return <p className="text-sm text-muted-foreground">正在加载当前账号信息…</p>;
  }
  if (session.status === 'anonymous') {
    return <Navigate to="/login" replace />;
  }
  return (
    <Navigate
      to={{ pathname: resolveHomePath(session), search: location.search }}
      replace
    />
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<AppLayout />}>
        <Route index element={<HomeRedirect />} />
        {appModules.map((module) => (
          <Route
            key={module.path}
            path={module.path}
            element={
              <RequirePermission permission={module.permission}>
                {modulePages[module.path] ?? (
                  <ModulePlaceholder title={module.title} description={module.description} />
                )}
              </RequirePermission>
            }
          />
        ))}
        <Route
          path="tenants/:tenantId"
          element={
            <RequirePermission permission="tenant:read">
              <TenantDetailPage />
            </RequirePermission>
          }
        />
        <Route
          path="workspaces/:workspaceId"
          element={
            <RequirePermission permission="workspace:read">
              <WorkspaceDetailPage />
            </RequirePermission>
          }
        />
        <Route
          path="workspaces/:workspaceId/members"
          element={
            <RequirePermission permission="workspace:read">
              <MembersPage />
            </RequirePermission>
          }
        />
        <Route
          path="agents/:agentId"
          element={
            <RequirePermission permission="agent:read">
              <AgentDetailPage />
            </RequirePermission>
          }
        />
        <Route
          path="runs/:runId"
          element={
            <RequirePermission permission="run:read">
              <RunDetailPage />
            </RequirePermission>
          }
        />
        <Route
          path="*"
          element={<ModulePlaceholder title="页面不存在" description="请从左侧导航选择模块" />}
        />
      </Route>
    </Routes>
  );
}
