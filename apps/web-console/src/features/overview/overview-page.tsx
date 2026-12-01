import { useState } from 'react';
import { Link } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useSession } from '@/app/session';
import { PageEmpty, PageError, PageLoading } from '@/components/feedback/page-state';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { useAgents } from '@/features/agents/agents-hooks';
import { useChannels } from '@/features/channels/channels-hooks';
import {
  useHandoffs,
  useOfflineMessages,
  useToolApprovals,
} from '@/features/collaboration/collaboration-hooks';
import { useKnowledgeBases } from '@/features/knowledge/knowledge-hooks';
import { useWorkspaceRuns } from '@/features/runs/runs-hooks';
import { useTenants } from '@/features/tenants/tenants-hooks';
import { useTools } from '@/features/tools/tools-hooks';
import { WorkspacePicker } from '@/features/workspaces/workspace-picker';
import { useWorkspaces } from '@/features/workspaces/workspaces-hooks';

export function OverviewPage() {
  const session = useSession();
  if (session.status !== 'authenticated') {
    return null;
  }
  return session.scope === 'platform' ? <PlatformOverview /> : <TenantOverview />;
}

function PlatformOverview() {
  const api = useApi();
  const tenants = useTenants(api);
  const [tenantId, setTenantId] = useState('');
  const [workspaceId, setWorkspaceId] = useState('');
  const workspaces = useWorkspaces(api, tenantId || undefined, {
    enabled: Boolean(tenantId),
  });

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">工作台</h1>
        <p className="text-sm text-muted-foreground">
          平台与工作空间的关键状态、待办与最近运行。
        </p>
      </header>

      <WorkspacePicker
        value={workspaceId}
        onChange={setWorkspaceId}
        onTenantChange={setTenantId}
      />

      <section className="grid gap-3 sm:grid-cols-2">
        <MetricCard
          label="租户数"
          value={tenants.data?.length}
          isLoading={tenants.isPending}
          isError={tenants.isError}
          onRetry={() => void tenants.refetch()}
        />
        <MetricCard
          label="当前租户工作空间数"
          value={workspaces.data?.length}
          isLoading={!tenantId || workspaces.isPending}
          isError={workspaces.isError}
          onRetry={() => void workspaces.refetch()}
        />
      </section>

      {workspaceId ? (
        <WorkspaceDashboard workspaceId={workspaceId} />
      ) : (
        <PageEmpty title="尚未选择工作空间" description="选择工作空间后查看关键状态。" />
      )}
    </section>
  );
}

function TenantOverview() {
  const [workspaceId, setWorkspaceId] = useState('');

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">工作台</h1>
        <p className="text-sm text-muted-foreground">
          本租户工作空间的关键状态、待办与最近运行。
        </p>
      </header>

      <div className="max-w-sm">
        <WorkspacePicker value={workspaceId} onChange={setWorkspaceId} />
      </div>

      {workspaceId ? (
        <WorkspaceDashboard workspaceId={workspaceId} />
      ) : (
        <PageEmpty title="尚未选择工作空间" description="选择工作空间后查看关键状态。" />
      )}
    </section>
  );
}

function WorkspaceDashboard({ workspaceId }: { workspaceId: string }) {
  const api = useApi();
  const channels = useChannels(api, workspaceId);
  const agents = useAgents(api, workspaceId);
  const knowledge = useKnowledgeBases(api, workspaceId);
  const tools = useTools(api, workspaceId);
  const handoffs = useHandoffs(api, workspaceId);
  const offline = useOfflineMessages(api, workspaceId, 'pending');
  const approvals = useToolApprovals(api, workspaceId);
  const runs = useWorkspaceRuns(api, workspaceId);

  return (
    <div className="space-y-4">
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="渠道"
          value={channels.data?.channels.length}
          isLoading={channels.isPending}
          isError={channels.isError}
          onRetry={() => void channels.refetch()}
        />
        <MetricCard
          label="Agent"
          value={agents.data?.length}
          isLoading={agents.isPending}
          isError={agents.isError}
          onRetry={() => void agents.refetch()}
        />
        <MetricCard
          label="知识库"
          value={knowledge.data?.length}
          isLoading={knowledge.isPending}
          isError={knowledge.isError}
          onRetry={() => void knowledge.refetch()}
        />
        <MetricCard
          label="工具"
          value={tools.data?.length}
          isLoading={tools.isPending}
          isError={tools.isError}
          onRetry={() => void tools.refetch()}
        />
      </section>

      <section className="grid gap-3 sm:grid-cols-3">
        <MetricCard
          label="接管记录"
          value={handoffs.data?.length}
          isLoading={handoffs.isPending}
          isError={handoffs.isError}
          onRetry={() => void handoffs.refetch()}
        />
        <MetricCard
          label="待处理离线留言"
          value={offline.data?.length}
          isLoading={offline.isPending}
          isError={offline.isError}
          onRetry={() => void offline.refetch()}
        />
        <MetricCard
          label="待审批工具"
          value={approvals.data?.length}
          isLoading={approvals.isPending}
          isError={approvals.isError}
          onRetry={() => void approvals.refetch()}
        />
      </section>

      <RecentRuns runs={runs} />
      <QuickLinks />
    </div>
  );
}

function MetricCard({
  label,
  value,
  isLoading,
  isError,
  onRetry,
}: {
  label: string;
  value?: number;
  isLoading: boolean;
  isError: boolean;
  onRetry?: () => void;
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardDescription>{label}</CardDescription>
        <CardTitle className="text-2xl" data-testid={`metric-${label}`}>
          {isLoading ? '…' : isError ? '—' : (value ?? 0)}
        </CardTitle>
      </CardHeader>
      {isError && (
        <CardContent>
          <div className="flex items-center justify-between gap-2">
            <span role="alert" className="text-xs text-destructive">
              加载失败
            </span>
            <Button variant="ghost" size="xs" onClick={onRetry}>
              重试
            </Button>
          </div>
        </CardContent>
      )}
    </Card>
  );
}

function RecentRuns({
  runs,
}: {
  runs: ReturnType<typeof useWorkspaceRuns>;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>最近运行</CardTitle>
        <CardDescription>最近 10 条 Agent Run。</CardDescription>
      </CardHeader>
      <CardContent>
        {runs.isPending ? (
          <PageLoading message="正在加载运行…" />
        ) : runs.isError ? (
          <PageError
            message={runs.error instanceof ApiError ? runs.error.message : '运行加载失败'}
            onRetry={() => void runs.refetch()}
          />
        ) : !runs.data?.items.length ? (
          <p className="text-sm text-muted-foreground">暂无运行记录。</p>
        ) : (
          <ul className="divide-y">
            {runs.data.items.map((run) => (
              <li key={run.id} className="flex items-center justify-between gap-3 py-2">
                <Link
                  className="font-mono text-xs underline-offset-4 hover:underline"
                  to={`/runs/${run.id}`}
                >
                  {run.id}
                </Link>
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <Badge variant="outline">{run.state}</Badge>
                  <span>
                    {run.createdAt
                      ? new Date(run.createdAt).toLocaleString()
                      : '—'}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function QuickLinks() {
  const links: Array<{ to: string; label: string }> = [
    { to: '/channels', label: '渠道' },
    { to: '/agents', label: 'Agent' },
    { to: '/knowledge', label: '知识库' },
    { to: '/tools', label: '工具' },
    { to: '/collaboration', label: '协作' },
    { to: '/audit', label: '审计' },
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>快捷入口</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap gap-2">
          {links.map((link) => (
            <Button key={link.to} variant="outline" size="sm" asChild>
              <Link to={link.to}>{link.label}</Link>
            </Button>
          ))}
        </div>
        <p className="text-xs text-muted-foreground">
          运营指标（解决率、用量、成本）将在 M6 交付，当前暂未启用。
        </p>
      </CardContent>
    </Card>
  );
}
