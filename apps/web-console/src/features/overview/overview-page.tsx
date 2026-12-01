import type { ColumnDef } from '@tanstack/react-table';
import { Link, useLocation } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useScope } from '@/app/scope';
import { useSession } from '@/app/session';
import { DataTable } from '@/components/data-table/data-table';
import { PageEmpty, PageError } from '@/components/feedback/page-state';
import { PageHeader } from '@/components/page-header';
import { RelativeTime } from '@/components/relative-time';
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
import type { AgentRun } from '@/features/runs/runs-api';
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
  const runs = useWorkspaceRuns(api, workspaceId, 50);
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
    <div className="space-y-6">
      <section className="space-y-2">
        <h2 className="text-sm font-medium text-muted-foreground">今日待办</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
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
        </div>
      </section>

      <section className="space-y-2">
        <h2 className="text-sm font-medium text-muted-foreground">AI 运行</h2>
        <RunOverview runs={runs} />
      </section>

      <RecentRuns runs={runs} workspaceId={workspaceId} />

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
            label="AI 智能体"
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

      <p className="text-xs text-muted-foreground">
        运营指标（解决率、用量、成本）将在 M6 交付，当前暂未启用。
      </p>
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

function RunOverview({ runs }: { runs: ReturnType<typeof useWorkspaceRuns> }) {
  const items = runs.data?.items ?? [];
  const succeeded = items.filter((run) => run.state === 'succeeded').length;
  const failed = items.filter((run) => run.state === 'failed').length;
  const durations = items
    .map((run) =>
      run.startedAt && run.finishedAt
        ? new Date(run.finishedAt).getTime() - new Date(run.startedAt).getTime()
        : null,
    )
    .filter((value): value is number => value !== null);
  const average =
    durations.length > 0
      ? durations.reduce((sum, value) => sum + value, 0) / durations.length
      : null;

  const value = (input: number | null) =>
    runs.isPending ? '…' : runs.isError ? '—' : input === null ? '—' : input;
  const averageLabel =
    average === null ? null : average < 1000 ? `${Math.round(average)} ms` : `${(average / 1000).toFixed(1)} s`;

  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <Stat label="运行数" value={value(items.length)} />
      <Stat label="成功" value={value(succeeded)} />
      <Stat label="失败" value={value(failed)} />
      <Stat label="平均耗时" value={runs.isPending || runs.isError ? '…' : (averageLabel ?? '—')} />
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="rounded-lg border bg-card p-4">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
    </div>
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

  const columns: ColumnDef<AgentRun, unknown>[] = [
    {
      accessorKey: 'state',
      header: '状态',
      cell: ({ getValue }) => <RunStateBadge state={String(getValue())} />,
    },
    {
      id: 'agent',
      header: 'AI 智能体',
      cell: ({ row }) => agentName(row.original.agentId),
    },
    {
      id: 'time',
      header: '时间',
      cell: ({ row }) => <RelativeTime value={row.original.createdAt} />,
    },
    {
      id: 'duration',
      header: '耗时',
      cell: ({ row }) => {
        const { startedAt, finishedAt } = row.original;
        if (!startedAt || !finishedAt) {
          return '—';
        }
        const ms = new Date(finishedAt).getTime() - new Date(startedAt).getTime();
        return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
      },
    },
    {
      id: 'actions',
      header: '操作',
      cell: ({ row }) => (
        <Button variant="outline" size="sm" asChild>
          <Link
            to={{ pathname: `/runs/${row.original.id}`, search: location.search }}
          >
            查看
          </Link>
        </Button>
      ),
    },
  ];

  return (
    <section className="space-y-2">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-medium text-muted-foreground">最近运行</h2>
        <Link
          className="text-xs text-muted-foreground underline-offset-4 hover:underline"
          to={{ pathname: '/runs', search: location.search }}
        >
          查看全部
        </Link>
      </div>
      <DataTable
        columns={columns}
        data={(runs.data?.items ?? []).slice(0, 5)}
        isLoading={runs.isPending}
        errorMessage={
          runs.isError
            ? runs.error instanceof ApiError
              ? runs.error.message
              : '运行加载失败'
            : null
        }
        onRetry={() => void runs.refetch()}
        emptyMessage="暂无运行记录"
        emptyAction={
          <Button variant="outline" size="sm" asChild>
            <Link to={{ pathname: '/channels', search: location.search }}>
              连接 Chatwoot
            </Link>
          </Button>
        }
      />
    </section>
  );
}
