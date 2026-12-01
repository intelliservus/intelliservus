import { Link, useLocation } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useScope } from '@/app/scope';
import { useSession } from '@/app/session';
import { PageEmpty, PageError, PageLoading } from '@/components/feedback/page-state';
import { PageHeader } from '@/components/page-header';
import { RunStateBadge } from '@/components/status-badge';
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
  useWorkspaceDrafts,
} from '@/features/collaboration/collaboration-hooks';
import { useKnowledgeBases } from '@/features/knowledge/knowledge-hooks';
import { useWorkspaceRuns } from '@/features/runs/runs-hooks';
import { useTools } from '@/features/tools/tools-hooks';

export function OverviewPage() {
  const session = useSession();
  const scope = useScope();

  if (session.status !== 'authenticated') {
    return null;
  }

  return (
    <section className="space-y-4">
      <PageHeader
        title="工作台"
        description={
          scope.isPlatform
            ? '平台与工作空间的关键状态、待办与最近运行。'
            : '本租户工作空间的关键状态、待办与最近运行。'
        }
      />

      {scope.isPlatform && (
        <section className="grid gap-3 sm:grid-cols-2">
          <MetricCard
            label="租户数"
            value={scope.tenantOptions.length}
            isLoading={scope.tenantsLoading}
            isError={scope.status === 'invalid' && scope.tenantOptions.length === 0}
          />
          <MetricCard
            label="当前租户工作空间数"
            value={scope.workspaceOptions.length}
            isLoading={!scope.tenantId || scope.workspacesLoading}
            isError={scope.status === 'invalid' && Boolean(scope.tenantId)}
          />
        </section>
      )}

      {scope.status === 'invalid' && scope.error ? (
        <PageError message={scope.error} />
      ) : scope.workspaceId ? (
        <WorkspaceDashboard workspaceId={scope.workspaceId} />
      ) : (
        <PageEmpty
          title="尚未选择工作空间"
          description="在顶部选择租户与工作空间后查看关键状态。"
        />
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
  const drafts = useWorkspaceDrafts(api, workspaceId, 'pending');
  const offline = useOfflineMessages(api, workspaceId, 'pending');
  const approvals = useToolApprovals(api, workspaceId);
  const runs = useWorkspaceRuns(api, workspaceId);
  const failedRuns = useWorkspaceRuns(api, workspaceId, 50, 'failed');
  const location = useLocation();

  const pendingHandoffs = (handoffs.data ?? []).filter(
    (handoff) => handoff.status === 'pending',
  ).length;
  const pendingApprovals = (approvals.data ?? []).filter(
    (approval) => approval.state === 'pending',
  ).length;
  const queueHref = { pathname: '/queues', search: location.search };

  return (
    <div className="space-y-4">
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <AttentionCard
          label="待接管"
          value={pendingHandoffs}
          to={queueHref}
          isLoading={handoffs.isPending}
          isError={handoffs.isError}
        />
        <AttentionCard
          label="待确认草稿"
          value={drafts.data?.items.length}
          to={queueHref}
          isLoading={drafts.isPending}
          isError={drafts.isError}
        />
        <AttentionCard
          label="待审批工具"
          value={pendingApprovals}
          to={queueHref}
          isLoading={approvals.isPending}
          isError={approvals.isError}
        />
        <AttentionCard
          label="离线留言"
          value={offline.data?.length}
          to={queueHref}
          isLoading={offline.isPending}
          isError={offline.isError}
        />
        <AttentionCard
          label="失败 Run"
          value={failedRuns.data?.items.length}
          to={queueHref}
          isLoading={failedRuns.isPending}
          isError={failedRuns.isError}
        />
      </section>

      <section className="space-y-2">
        <h2 className="text-sm font-medium text-muted-foreground">资源</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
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
        </div>
      </section>

      <RecentRuns runs={runs} workspaceId={workspaceId} />
      <QuickLinks />
    </div>
  );
}

function AttentionCard({
  label,
  value,
  to,
  isLoading,
  isError,
}: {
  label: string;
  value?: number;
  to: { pathname: string; search: string };
  isLoading: boolean;
  isError: boolean;
}) {
  return (
    <Link
      to={to}
      className="block rounded-lg border bg-card p-4 transition-colors hover:bg-accent"
    >
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 text-2xl font-semibold" data-testid={`attention-${label}`}>
        {isLoading ? '…' : isError ? '—' : (value ?? 0)}
      </p>
    </Link>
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
      {isError && onRetry && (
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
  workspaceId,
}: {
  runs: ReturnType<typeof useWorkspaceRuns>;
  workspaceId: string;
}) {
  const api = useApi();
  const agents = useAgents(api, workspaceId);
  const location = useLocation();
  const agentName = (agentId: string) =>
    (agents.data ?? []).find((agent) => agent.id === agentId)?.name ?? agentId.slice(0, 8);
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
                  to={{ pathname: `/runs/${run.id}`, search: location.search }}
                >
                  {run.id}
                </Link>
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <span>{agentName(run.agentId)}</span>
                  <RunStateBadge state={run.state} />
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
  const location = useLocation();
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
              <Link to={{ pathname: link.to, search: location.search }}>{link.label}</Link>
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
