import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { Link } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useSession } from '@/app/session';
import { DataTable } from '@/components/data-table/data-table';
import { ConfirmDialog } from '@/components/feedback/confirm-dialog';
import { PageEmpty, PageError, PageLoading } from '@/components/feedback/page-state';
import { NameForm } from '@/components/form/name-form';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { useTenants } from '@/features/tenants/tenants-hooks';
import type { Workspace } from '@/features/workspaces/workspaces-api';
import {
  useCreateWorkspace,
  useDeleteWorkspace,
  useWorkspaces,
} from '@/features/workspaces/workspaces-hooks';

export function WorkspacesPage() {
  const session = useSession();
  if (session.status !== 'authenticated') {
    return null;
  }
  if (session.scope === 'platform') {
    return <PlatformWorkspaces />;
  }
  if (!session.tenantId) {
    return <PageError message="当前账号没有可用的租户范围。" />;
  }
  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">工作空间</h1>
        <p className="text-sm text-muted-foreground">管理工作空间与成员范围。</p>
      </header>
      <WorkspacesPanel
        tenantId={session.tenantId}
        canManage={session.permissions.includes('workspace:manage')}
      />
    </section>
  );
}

function PlatformWorkspaces() {
  const api = useApi();
  const session = useSession();
  const tenants = useTenants(api);
  const [tenantId, setTenantId] = useState('');
  const canManage =
    session.status === 'authenticated' && session.permissions.includes('workspace:manage');

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">工作空间</h1>
        <p className="text-sm text-muted-foreground">
          选择租户后管理工作空间与成员。
        </p>
      </header>

      <div className="space-y-1.5">
        <label className="text-sm font-medium" htmlFor="tenant-select">
          目标租户
        </label>
        {tenants.isPending ? (
          <PageLoading message="正在加载租户…" />
        ) : tenants.isError ? (
          <PageError
            message={tenants.error instanceof ApiError ? tenants.error.message : '租户加载失败'}
            onRetry={() => void tenants.refetch()}
          />
        ) : (
          <select
            id="tenant-select"
            className="h-9 w-full max-w-sm rounded-md border bg-background px-3 text-sm"
            value={tenantId}
            onChange={(event) => setTenantId(event.target.value)}
          >
            <option value="">请选择租户</option>
            {(tenants.data ?? []).map((tenant) => (
              <option key={tenant.id} value={tenant.id}>
                {tenant.name}
              </option>
            ))}
          </select>
        )}
      </div>

      {tenantId ? (
        <WorkspacesPanel tenantId={tenantId} canManage={canManage} />
      ) : (
        <PageEmpty title="尚未选择租户" description="选择租户后查看其工作空间。" />
      )}
    </section>
  );
}

function WorkspacesPanel({
  tenantId,
  canManage,
}: {
  tenantId: string;
  canManage: boolean;
}) {
  const api = useApi();
  const workspaces = useWorkspaces(api, tenantId);
  const createWorkspace = useCreateWorkspace(api);
  const deleteWorkspace = useDeleteWorkspace(api);
  const [deleting, setDeleting] = useState<Workspace | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const columns: ColumnDef<Workspace, unknown>[] = [
    {
      accessorKey: 'name',
      header: '名称',
      cell: ({ row }) => (
        <Link
          className="font-medium underline-offset-4 hover:underline"
          to={`/workspaces/${row.original.id}`}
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
          {getValue() === 'active' ? '启用' : '归档'}
        </Badge>
      ),
    },
    {
      id: 'actions',
      header: '操作',
      cell: ({ row }) => (
        <div className="flex gap-2">
          <Button variant="outline" size="sm" asChild>
            <Link to={`/workspaces/${row.original.id}/members`}>成员</Link>
          </Button>
          {canManage && (
            <Button
              variant="destructive"
              size="sm"
              onClick={() => setDeleting(row.original)}
            >
              删除
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      {canManage && (
        <Card>
          <CardHeader>
            <CardTitle>创建工作空间</CardTitle>
            <CardDescription>工作空间用于隔离渠道、Agent 与成员范围。</CardDescription>
          </CardHeader>
          <CardContent>
            <NameForm
              label="工作空间名称"
              submitLabel="创建工作空间"
              placeholder="例如：售后支持"
              onSubmit={async (name) => {
                setActionError(null);
                await createWorkspace.mutateAsync({ input: { name }, tenantId });
              }}
            />
          </CardContent>
        </Card>
      )}

      {actionError && <PageError message={actionError} />}

      {workspaces.isPending ? (
        <PageLoading message="正在加载工作空间…" />
      ) : workspaces.isError ? (
        <PageError
          message={
            workspaces.error instanceof ApiError ? workspaces.error.message : '工作空间加载失败'
          }
          onRetry={() => void workspaces.refetch()}
        />
      ) : (
        <DataTable
          columns={columns}
          data={workspaces.data ?? []}
          emptyMessage="暂无工作空间"
        />
      )}

      <ConfirmDialog
        open={deleting !== null}
        title="删除工作空间？"
        description={deleting ? `将删除「${deleting.name}」，操作不可恢复。` : undefined}
        confirmLabel="删除"
        onCancel={() => setDeleting(null)}
        onConfirm={() => {
          if (!deleting) {
            return;
          }
          void deleteWorkspace.mutateAsync(deleting.id).then(
            () => setDeleting(null),
            (error: unknown) => {
              setActionError(error instanceof ApiError ? error.message : '删除失败');
              setDeleting(null);
            },
          );
        }}
      />
    </div>
  );
}
