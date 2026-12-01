import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useScope } from '@/app/scope';
import { DataTable } from '@/components/data-table/data-table';
import { PageEmpty, PageError } from '@/components/feedback/page-state';
import { PageHeader } from '@/components/page-header';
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
import type { AgentRun } from '@/features/runs/runs-api';
import { useRunPage } from '@/features/runs/runs-hooks';

const RUN_STATES = [
  { value: '', label: '全部状态' },
  { value: 'queued', label: '排队' },
  { value: 'running', label: '运行中' },
  { value: 'succeeded', label: '成功' },
  { value: 'failed', label: '失败' },
  { value: 'cancelled', label: '已取消' },
  { value: 'superseded', label: '被替代' },
] as const;

const STATE_LABELS: Record<string, string> = {
  queued: '排队',
  running: '运行中',
  succeeded: '成功',
  failed: '失败',
  cancelled: '已取消',
  superseded: '被替代',
};

function formatWhen(value?: string | null): string {
  return value ? new Date(value).toLocaleString() : '—';
}

function formatDuration(run: AgentRun): string {
  if (!run.startedAt || !run.finishedAt) {
    return '—';
  }
  const ms = new Date(run.finishedAt).getTime() - new Date(run.startedAt).getTime();
  if (ms < 1000) {
    return `${ms} ms`;
  }
  return `${(ms / 1000).toFixed(1)} s`;
}

export function RunsPage() {
  const scope = useScope();
  const [searchParams, setSearchParams] = useSearchParams();
  const state = searchParams.get('runState') ?? '';

  return (
    <section className="space-y-4">
      <PageHeader
        title="运行"
        description="查看当前工作空间的 Agent Run，进入详情查看全链路 Trace。"
      />

      {scope.status === 'invalid' && scope.error ? (
        <PageError message={scope.error} />
      ) : scope.workspaceId ? (
        <>
          <div className="flex flex-wrap items-end gap-3">
            <label className="space-y-1 text-sm">
              <span className="font-medium">状态</span>
              <select
                aria-label="运行状态"
                className="h-9 rounded-md border bg-background px-3"
                value={state}
                onChange={(event) => {
                  const next = new URLSearchParams(searchParams);
                  if (event.target.value) {
                    next.set('runState', event.target.value);
                  } else {
                    next.delete('runState');
                  }
                  setSearchParams(next);
                }}
              >
                {RUN_STATES.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
            <Link
              className="pb-2 text-sm text-muted-foreground underline-offset-4 hover:underline"
              to={{ pathname: '/queues', search: searchParams.toString() }}
            >
              前往待办中心
            </Link>
          </div>
          <RunsTable key={state} workspaceId={scope.workspaceId} state={state} />
        </>
      ) : (
        <PageEmpty
          title="尚未选择工作空间"
          description="在顶部选择工作空间后查看运行列表。"
        />
      )}

      <RunLookup />
    </section>
  );
}

function RunsTable({
  workspaceId,
  state,
}: {
  workspaceId: string;
  state: string;
}) {
  const api = useApi();
  const searchParams = useSearchParams()[0];
  const agents = useAgents(api, workspaceId);
  const page = useRunPage(api, workspaceId, state || undefined);

  const agentName = (agentId: string) =>
    (agents.data ?? []).find((agent) => agent.id === agentId)?.name ?? agentId.slice(0, 8);

  const columns: ColumnDef<AgentRun, unknown>[] = [
    {
      accessorKey: 'state',
      header: '状态',
      cell: ({ getValue }) => (
        <Badge variant={getValue() === 'failed' ? 'destructive' : 'outline'}>
          {STATE_LABELS[String(getValue())] ?? String(getValue())}
        </Badge>
      ),
    },
    {
      id: 'agent',
      header: 'Agent',
      cell: ({ row }) => agentName(row.original.agentId),
    },
    {
      id: 'conversation',
      header: '会话',
      cell: ({ row }) => (
        <span className="font-mono text-xs">
          {row.original.conversationId.slice(0, 8)}
        </span>
      ),
    },
    {
      id: 'started',
      header: '开始时间',
      cell: ({ row }) => formatWhen(row.original.startedAt ?? row.original.createdAt),
    },
    {
      id: 'duration',
      header: '耗时',
      cell: ({ row }) => formatDuration(row.original),
    },
    {
      id: 'tokens',
      header: 'token',
      cell: ({ row }) => {
        const input = row.original.inputTokens ?? 0;
        const output = row.original.outputTokens ?? 0;
        return input || output ? `${input} / ${output}` : '—';
      },
    },
    {
      id: 'actions',
      header: '操作',
      cell: ({ row }) => (
        <Button variant="outline" size="sm" asChild>
          <Link
            to={{
              pathname: `/runs/${row.original.id}`,
              search: searchParams.toString(),
            }}
          >
            查看
          </Link>
        </Button>
      ),
    },
  ];

  return (
    <DataTable
      columns={columns}
      data={page.items}
      isLoading={page.isLoading}
      errorMessage={
        page.error instanceof ApiError
          ? page.error.message
          : page.error
            ? '运行列表加载失败'
            : null
      }
      emptyMessage="暂无运行记录"
      pagination={{
        hasNext: page.hasNext,
        hasPrev: page.hasPrev,
        onNext: page.next,
        onPrev: page.prev,
      }}
    />
  );
}

function RunLookup() {
  const navigate = useNavigate();
  const [runId, setRunId] = useState('');
  const searchParams = useSearchParams()[0];

  return (
    <Card>
      <CardHeader>
        <CardTitle>按 Run ID 查询</CardTitle>
        <CardDescription>已知 Run ID 时可直接打开详情。</CardDescription>
      </CardHeader>
      <CardContent>
        <form
          className="flex flex-col gap-2 sm:flex-row"
          onSubmit={(event) => {
            event.preventDefault();
            if (runId.trim()) {
              const search = searchParams.toString();
              navigate(
                search
                  ? `/runs/${runId.trim()}?${search}`
                  : `/runs/${runId.trim()}`,
              );
            }
          }}
        >
          <input
            aria-label="Run ID"
            className="h-9 flex-1 rounded-md border bg-background px-3 font-mono text-sm"
            value={runId}
            onChange={(event) => setRunId(event.target.value)}
            placeholder="00000000-0000-0000-0000-000000000000"
          />
          <Button type="submit" disabled={!runId.trim()}>
            查看运行
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
