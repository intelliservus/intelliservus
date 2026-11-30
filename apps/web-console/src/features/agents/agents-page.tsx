import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { Link } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useSession } from '@/app/session';
import { DataTable } from '@/components/data-table/data-table';
import { PageEmpty, PageError, PageLoading } from '@/components/feedback/page-state';
import { NameForm } from '@/components/form/name-form';
import { Badge } from '@/components/ui/badge';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import type { Agent } from '@/features/agents/agents-api';
import { useAgents, useCreateAgent } from '@/features/agents/agents-hooks';
import { WorkspacePicker } from '@/features/workspaces/workspace-picker';

export function AgentsPage() {
  const [workspaceId, setWorkspaceId] = useState('');

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">Agent</h1>
        <p className="text-sm text-muted-foreground">
          管理 Agent 草稿、版本与发布。
        </p>
      </header>

      <WorkspacePicker value={workspaceId} onChange={setWorkspaceId} />

      {workspaceId ? (
        <AgentsPanel workspaceId={workspaceId} />
      ) : (
        <PageEmpty title="尚未选择工作空间" description="选择工作空间后管理 Agent。" />
      )}
    </section>
  );
}

function AgentsPanel({ workspaceId }: { workspaceId: string }) {
  const api = useApi();
  const session = useSession();
  const agents = useAgents(api, workspaceId);
  const createAgent = useCreateAgent(api, workspaceId);
  const [actionError, setActionError] = useState<string | null>(null);

  const canManage =
    session.status === 'authenticated' && session.permissions.includes('agent:manage');

  const columns: ColumnDef<Agent, unknown>[] = [
    {
      accessorKey: 'name',
      header: '名称',
      cell: ({ row }) => (
        <Link
          className="font-medium underline-offset-4 hover:underline"
          to={`/agents/${row.original.id}`}
        >
          {row.original.name}
        </Link>
      ),
    },
    {
      accessorKey: 'status',
      header: '状态',
      cell: ({ getValue }) => (
        <Badge variant={getValue() === 'active' ? 'secondary' : 'outline'}>
          {getValue() === 'active' ? '启用' : '已归档'}
        </Badge>
      ),
    },
    {
      id: 'version',
      header: '当前版本',
      cell: ({ row }) =>
        row.original.activeVersionId ? (
          <Badge>已发布</Badge>
        ) : (
          <span className="text-sm text-muted-foreground">未发布</span>
        ),
    },
  ];

  return (
    <div className="space-y-4">
      {canManage && (
        <Card>
          <CardHeader>
            <CardTitle>创建 Agent</CardTitle>
            <CardDescription>创建后可编辑草稿、生成版本并发布。</CardDescription>
          </CardHeader>
          <CardContent>
            <NameForm
              label="Agent 名称"
              submitLabel="创建 Agent"
              placeholder="例如：售后客服"
              onSubmit={async (name) => {
                setActionError(null);
                await createAgent.mutateAsync({ name });
              }}
            />
          </CardContent>
        </Card>
      )}

      {actionError && <PageError message={actionError} />}

      {agents.isPending ? (
        <PageLoading message="正在加载 Agent 列表…" />
      ) : agents.isError ? (
        <PageError
          message={agents.error instanceof ApiError ? agents.error.message : 'Agent 加载失败'}
          onRetry={() => void agents.refetch()}
        />
      ) : (
        <DataTable columns={columns} data={agents.data ?? []} emptyMessage="暂无 Agent" />
      )}
    </div>
  );
}
