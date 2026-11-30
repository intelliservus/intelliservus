import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { DataTable } from '@/components/data-table/data-table';
import { useCursorPagination } from '@/components/data-table/use-cursor-pagination';
import { PageError } from '@/components/feedback/page-state';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import type { AuditFilters, AuditLog } from '@/features/audit/audit-api';
import { createAuditApi } from '@/features/audit/audit-api';

const EMPTY_FILTERS: AuditFilters = {
  action: '',
  decision: '',
  resourceType: '',
  actorId: '',
  start: '',
  end: '',
};

export function AuditPage() {
  const [draft, setDraft] = useState<AuditFilters>(EMPTY_FILTERS);
  const [applied, setApplied] = useState<AuditFilters>(EMPTY_FILTERS);

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">审计</h1>
        <p className="text-sm text-muted-foreground">
          查询管理操作与安全拒绝记录。时间范围为 UTC。
        </p>
      </header>

      <Card>
        <CardHeader>
          <CardTitle>过滤</CardTitle>
          <CardDescription>按动作、决定、资源、操作者或时间范围筛选。</CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="grid gap-3 md:grid-cols-3"
            onSubmit={(event) => {
              event.preventDefault();
              setApplied({ ...draft });
            }}
          >
            <FilterInput
              label="动作"
              value={draft.action ?? ''}
              onChange={(value) => setDraft({ ...draft, action: value })}
            />
            <label className="space-y-1 text-sm">
              <span className="font-medium">决定</span>
              <select
                aria-label="决定"
                className="h-9 w-full rounded-md border bg-background px-3"
                value={draft.decision ?? ''}
                onChange={(event) =>
                  setDraft({
                    ...draft,
                    decision: event.target.value as AuditFilters['decision'],
                  })
                }
              >
                <option value="">全部</option>
                <option value="allow">allow</option>
                <option value="deny">deny</option>
              </select>
            </label>
            <FilterInput
              label="资源类型"
              value={draft.resourceType ?? ''}
              onChange={(value) => setDraft({ ...draft, resourceType: value })}
            />
            <FilterInput
              label="操作者 ID"
              value={draft.actorId ?? ''}
              onChange={(value) => setDraft({ ...draft, actorId: value })}
            />
            <label className="space-y-1 text-sm">
              <span className="font-medium">开始时间</span>
              <input
                aria-label="开始时间"
                type="datetime-local"
                className="h-9 w-full rounded-md border bg-background px-3"
                value={draft.start ?? ''}
                onChange={(event) => setDraft({ ...draft, start: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm">
              <span className="font-medium">结束时间</span>
              <input
                aria-label="结束时间"
                type="datetime-local"
                className="h-9 w-full rounded-md border bg-background px-3"
                value={draft.end ?? ''}
                onChange={(event) => setDraft({ ...draft, end: event.target.value })}
              />
            </label>
            <div className="flex items-end gap-2 md:col-span-3">
              <Button type="submit">查询</Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  setDraft(EMPTY_FILTERS);
                  setApplied(EMPTY_FILTERS);
                }}
              >
                清空
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <AuditTable key={JSON.stringify(applied)} filters={applied} />
    </section>
  );
}

function FilterInput({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="space-y-1 text-sm">
      <span className="font-medium">{label}</span>
      <input
        aria-label={label}
        className="h-9 w-full rounded-md border bg-background px-3"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}

function AuditTable({ filters }: { filters: AuditFilters }) {
  const api = useApi();
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const page = useCursorPagination<AuditLog>({
    queryKey: ['audit-logs', filters],
    pageSize: 20,
    fetchPage: ({ cursor, pageSize }) =>
      createAuditApi(api).list({ cursor, limit: pageSize, filters }),
  });

  const columns: ColumnDef<AuditLog, unknown>[] = [
    {
      accessorKey: 'createdAt',
      header: '时间',
      cell: ({ getValue }) => new Date(String(getValue())).toLocaleString(),
    },
    {
      id: 'actor',
      header: '操作者',
      cell: ({ row }) => row.original.actorId || row.original.actorType,
    },
    { accessorKey: 'action', header: '动作' },
    {
      id: 'resource',
      header: '资源',
      cell: ({ row }) =>
        `${row.original.resourceType}${row.original.resourceId ? ` / ${row.original.resourceId}` : ''}`,
    },
    {
      accessorKey: 'decision',
      header: '决定',
      cell: ({ getValue }) => (
        <Badge variant={getValue() === 'deny' ? 'destructive' : 'secondary'}>
          {String(getValue())}
        </Badge>
      ),
    },
    {
      id: 'details',
      header: '详情',
      cell: ({ row }) => {
        const expanded = expandedId === row.original.id;
        return (
          <div className="space-y-1">
            <Button
              variant="ghost"
              size="xs"
              onClick={() => setExpandedId(expanded ? null : row.original.id)}
            >
              {expanded ? '收起' : '展开'}
            </Button>
            {expanded && (
              <pre className="max-w-md overflow-auto rounded-md border bg-muted/30 p-2 text-xs">
                {JSON.stringify(row.original.details, null, 2)}
              </pre>
            )}
          </div>
        );
      },
    },
  ];

  if (page.error) {
    return (
      <PageError
        message={page.error instanceof ApiError ? page.error.message : '审计查询失败'}
        onRetry={() => void page.refetch()}
      />
    );
  }

  return (
    <DataTable
      columns={columns}
      data={page.items}
      isLoading={page.isLoading}
      emptyMessage="暂无审计记录"
      pagination={{
        hasNext: page.hasNext,
        hasPrev: page.hasPrev,
        onNext: page.next,
        onPrev: page.prev,
      }}
    />
  );
}
