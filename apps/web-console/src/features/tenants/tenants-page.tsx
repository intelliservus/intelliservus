import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { Link } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useSession } from '@/app/session';
import { ConfirmDialog } from '@/components/feedback/confirm-dialog';
import { PageError, PageLoading } from '@/components/feedback/page-state';
import { NameForm } from '@/components/form/name-form';
import { DataTable } from '@/components/data-table/data-table';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import {
  useCreateTenant,
  useDeleteTenant,
  useTenants,
} from '@/features/tenants/tenants-hooks';
import type { Tenant } from '@/features/tenants/tenants-api';

export function TenantsPage() {
  const api = useApi();
  const session = useSession();
  const tenants = useTenants(api);
  const createTenant = useCreateTenant(api);
  const deleteTenant = useDeleteTenant(api);
  const [deleting, setDeleting] = useState<Tenant | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const isPlatform = session.status === 'authenticated' && session.scope === 'platform';
  const canManage =
    session.status === 'authenticated' && session.permissions.includes('tenant:manage');

  const columns: ColumnDef<Tenant, unknown>[] = [
    {
      accessorKey: 'name',
      header: '名称',
      cell: ({ row }) => (
        <Link className="font-medium underline-offset-4 hover:underline" to={`/tenants/${row.original.id}`}>
          {row.original.name}
        </Link>
      ),
    },
    {
      accessorKey: 'status',
      header: '状态',
      cell: ({ getValue }) => (
        <Badge variant={getValue() === 'active' ? 'secondary' : 'outline'}>
          {getValue() === 'active' ? '启用' : '停用'}
        </Badge>
      ),
    },
    {
      id: 'actions',
      header: '操作',
      cell: ({ row }) => (
        <div className="flex gap-2">
          <Button variant="outline" size="sm" asChild>
            <Link to={`/tenants/${row.original.id}`}>查看</Link>
          </Button>
          {isPlatform && canManage && (
            <Button variant="destructive" size="sm" onClick={() => setDeleting(row.original)}>
              删除
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">租户</h1>
        <p className="text-sm text-muted-foreground">管理平台租户及其工作空间范围。</p>
      </header>

      {isPlatform && canManage && (
        <Card>
          <CardHeader>
            <CardTitle>创建租户</CardTitle>
            <CardDescription>创建后自动生成默认工作空间与角色。</CardDescription>
          </CardHeader>
          <CardContent>
            <NameForm
              label="租户名称"
              submitLabel="创建租户"
              placeholder="例如：示例科技有限公司"
              onSubmit={async (name) => {
                setActionError(null);
                await createTenant.mutateAsync({ name });
              }}
            />
          </CardContent>
        </Card>
      )}

      {actionError && <PageError message={actionError} />}

      {tenants.isPending ? (
        <PageLoading message="正在加载租户列表…" />
      ) : tenants.isError ? (
        <PageError
          message={tenants.error instanceof ApiError ? tenants.error.message : '租户加载失败'}
          onRetry={() => void tenants.refetch()}
        />
      ) : (
        <DataTable
          columns={columns}
          data={tenants.data ?? []}
          emptyMessage="暂无租户"
          errorMessage={deleteTenant.error instanceof ApiError ? deleteTenant.error.message : null}
        />
      )}

      <ConfirmDialog
        open={deleting !== null}
        title="删除租户？"
        description={
          deleting ? `将删除「${deleting.name}」及其工作空间，操作不可恢复。` : undefined
        }
        confirmLabel="删除"
        onCancel={() => setDeleting(null)}
        onConfirm={() => {
          if (!deleting) {
            return;
          }
          void deleteTenant.mutateAsync(deleting.id).then(
            () => setDeleting(null),
            (error: unknown) => {
              setActionError(error instanceof ApiError ? error.message : '删除失败');
              setDeleting(null);
            },
          );
        }}
      />
    </section>
  );
}
