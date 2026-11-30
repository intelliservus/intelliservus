import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { Link, useParams } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useSession } from '@/app/session';
import { DataTable } from '@/components/data-table/data-table';
import { ConfirmDialog } from '@/components/feedback/confirm-dialog';
import { PageError, PageLoading } from '@/components/feedback/page-state';
import { Button } from '@/components/ui/button';
import type { Member, MemberRole } from '@/features/members/members-api';
import {
  useMembers,
  useRemoveMember,
  useUpdateMemberRole,
} from '@/features/members/members-hooks';

const ROLES: MemberRole[] = ['tenant_admin', 'agent'];
const ROLE_LABELS: Record<MemberRole, string> = {
  tenant_admin: '租户管理员',
  agent: '客服',
};

export function MembersPage() {
  const api = useApi();
  const session = useSession();
  const { workspaceId = '' } = useParams();
  const members = useMembers(api, workspaceId);
  const updateRole = useUpdateMemberRole(api, workspaceId);
  const removeMember = useRemoveMember(api, workspaceId);
  const [removing, setRemoving] = useState<Member | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const canManage =
    session.status === 'authenticated' && session.permissions.includes('member:manage');

  const columns: ColumnDef<Member, unknown>[] = [
    {
      id: 'member',
      header: '成员',
      cell: ({ row }) => row.original.displayName || row.original.userId,
    },
    {
      id: 'role',
      header: '角色',
      cell: ({ row }) =>
        canManage ? (
          <select
            aria-label={`角色 ${row.original.userId}`}
            className="h-8 rounded-md border bg-background px-2 text-sm"
            value={row.original.roleName}
            onChange={(event) => {
              setActionError(null);
              void updateRole
                .mutateAsync({
                  userId: row.original.userId,
                  role: event.target.value as MemberRole,
                })
                .catch((error: unknown) => {
                  setActionError(
                    error instanceof ApiError ? error.message : '角色修改失败',
                  );
                });
            }}
          >
            {ROLES.map((role) => (
              <option key={role} value={role}>
                {ROLE_LABELS[role]}
              </option>
            ))}
          </select>
        ) : (
          ROLE_LABELS[row.original.roleName]
        ),
    },
    {
      id: 'actions',
      header: '操作',
      cell: ({ row }) =>
        canManage ? (
          <Button
            variant="destructive"
            size="sm"
            onClick={() => setRemoving(row.original)}
          >
            移除
          </Button>
        ) : null,
    },
  ];

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <Link
          className="text-sm text-muted-foreground hover:underline"
          to={`/workspaces/${workspaceId}`}
        >
          返回工作空间
        </Link>
        <h1 className="text-xl font-semibold tracking-tight">成员</h1>
        <p className="text-sm text-muted-foreground">查看成员、调整角色或移除成员。</p>
      </header>

      {actionError && <PageError message={actionError} />}

      {members.isPending ? (
        <PageLoading message="正在加载成员…" />
      ) : members.isError ? (
        <PageError
          message={members.error instanceof ApiError ? members.error.message : '成员加载失败'}
          onRetry={() => void members.refetch()}
        />
      ) : (
        <DataTable
          columns={columns}
          data={members.data ?? []}
          emptyMessage="暂无成员"
        />
      )}

      <ConfirmDialog
        open={removing !== null}
        title="移除成员？"
        description={removing ? `将移除「${removing.displayName || removing.userId}」。` : undefined}
        confirmLabel="移除"
        onCancel={() => setRemoving(null)}
        onConfirm={() => {
          if (!removing) {
            return;
          }
          void removeMember.mutateAsync(removing.userId).then(
            () => setRemoving(null),
            (error: unknown) => {
              setActionError(error instanceof ApiError ? error.message : '移除失败');
              setRemoving(null);
            },
          );
        }}
      />
    </section>
  );
}
