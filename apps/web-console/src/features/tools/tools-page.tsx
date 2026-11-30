import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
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
import { Textarea } from '@/components/ui/textarea';
import type {
  CreateToolVersionInput,
  Tool,
  ToolCredential,
  ToolVersion,
} from '@/features/tools/tools-api';
import {
  useCreateTool,
  useCreateToolCredential,
  useCreateToolVersion,
  useRevokeToolCredential,
  useTestTool,
  useToolCredentials,
  useTools,
} from '@/features/tools/tools-hooks';
import { WorkspacePicker } from '@/features/workspaces/workspace-picker';

const METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'] as const;
const RISKS = ['R0', 'R1', 'R2', 'R3'] as const;
const IDENTITIES = ['T0', 'T1', 'T2', 'T3'] as const;

export function ToolsPage() {
  const [workspaceId, setWorkspaceId] = useState('');

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">工具</h1>
        <p className="text-sm text-muted-foreground">
          定义受控工具、创建版本、测试并管理凭证。
        </p>
      </header>

      <WorkspacePicker value={workspaceId} onChange={setWorkspaceId} />

      {workspaceId ? (
        <ToolsPanel workspaceId={workspaceId} />
      ) : (
        <PageEmpty title="尚未选择工作空间" description="选择工作空间后管理工具。" />
      )}
    </section>
  );
}

function ToolsPanel({ workspaceId }: { workspaceId: string }) {
  const api = useApi();
  const session = useSession();
  const tools = useTools(api, workspaceId);
  const createTool = useCreateTool(api, workspaceId);
  const [selected, setSelected] = useState<Tool | null>(null);

  const canManage =
    session.status === 'authenticated' && session.permissions.includes('tool:manage');

  const columns: ColumnDef<Tool, unknown>[] = [
    { accessorKey: 'name', header: '名称' },
    {
      accessorKey: 'status',
      header: '状态',
      cell: ({ getValue }) => (
        <Badge variant={getValue() === 'active' ? 'secondary' : 'outline'}>
          {getValue() === 'active' ? '启用' : String(getValue())}
        </Badge>
      ),
    },
    {
      id: 'description',
      header: '描述',
      cell: ({ row }) => row.original.description || '—',
    },
    {
      id: 'actions',
      header: '操作',
      cell: ({ row }) => (
        <Button variant="outline" size="sm" onClick={() => setSelected(row.original)}>
          打开
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      {canManage && (
        <Card>
          <CardHeader>
            <CardTitle>创建工具</CardTitle>
            <CardDescription>创建后为工具定义不可变版本。</CardDescription>
          </CardHeader>
          <CardContent>
            <NameForm
              label="工具名称"
              submitLabel="创建工具"
              placeholder="例如：订单查询"
              onSubmit={async (name) => {
                await createTool.mutateAsync({ name });
              }}
            />
          </CardContent>
        </Card>
      )}

      {tools.isPending ? (
        <PageLoading message="正在加载工具…" />
      ) : tools.isError ? (
        <PageError
          message={tools.error instanceof ApiError ? tools.error.message : '工具加载失败'}
          onRetry={() => void tools.refetch()}
        />
      ) : (
        <DataTable columns={columns} data={tools.data ?? []} emptyMessage="暂无工具" />
      )}

      {selected && (
        <ToolDetail
          tool={selected}
          canManage={canManage}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}

function ToolDetail({
  tool,
  canManage,
  onClose,
}: {
  tool: Tool;
  canManage: boolean;
  onClose: () => void;
}) {
  return (
    <Card>
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1">
            <CardTitle>{tool.name}</CardTitle>
            <CardDescription>{tool.description || '工具详情'}</CardDescription>
          </div>
          <Button variant="ghost" size="sm" onClick={onClose}>
            关闭
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-6">
        {canManage && <VersionForm toolId={tool.id} />}
        {canManage && <TestForm toolId={tool.id} />}
        <CredentialsPanel toolId={tool.id} canManage={canManage} />
      </CardContent>
    </Card>
  );
}

function VersionForm({ toolId }: { toolId: string }) {
  const api = useApi();
  const createVersion = useCreateToolVersion(api, toolId);
  const [form, setForm] = useState({
    method: 'GET',
    url_template: '',
    request_schema: '{}',
    response_schema: '{}',
    response_fields: '',
    risk_level: 'R0',
    identity_level: '',
    ownership_required: false,
    timeout_ms: '15000',
  });
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<ToolVersion | null>(null);

  const submit = () => {
    setError(null);
    let requestSchema: unknown;
    let responseSchema: unknown;
    try {
      requestSchema = JSON.parse(form.request_schema);
    } catch {
      setError('请求 Schema 不是合法 JSON');
      return;
    }
    try {
      responseSchema = JSON.parse(form.response_schema);
    } catch {
      setError('响应 Schema 不是合法 JSON');
      return;
    }
    const input = {
      method: form.method,
      url_template: form.url_template.trim(),
      request_schema: requestSchema,
      response_schema: responseSchema,
      response_fields: form.response_fields
        .split(',')
        .map((item) => item.trim())
        .filter(Boolean),
      risk_level: form.risk_level,
      identity_level: form.identity_level || null,
      ownership_required: form.ownership_required,
      timeout_ms: Number(form.timeout_ms),
    } as unknown as CreateToolVersionInput;
    void createVersion.mutateAsync(input).then(
      (version) => setCreated(version),
      (err: unknown) => setError(err instanceof ApiError ? err.message : '创建版本失败'),
    );
  };

  return (
    <section className="space-y-3">
      <h3 className="text-base font-semibold">创建版本</h3>
      <div className="grid gap-3 md:grid-cols-2">
        <label className="space-y-1 text-sm">
          <span className="font-medium">方法</span>
          <select
            aria-label="HTTP 方法"
            className="h-9 w-full rounded-md border bg-background px-3"
            value={form.method}
            onChange={(event) => setForm({ ...form, method: event.target.value })}
          >
            {METHODS.map((method) => (
              <option key={method} value={method}>
                {method}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span className="font-medium">地址模板</span>
          <input
            aria-label="地址模板"
            className="h-9 w-full rounded-md border bg-background px-3"
            value={form.url_template}
            onChange={(event) => setForm({ ...form, url_template: event.target.value })}
            placeholder="https://api.example.com/orders/{id}"
          />
        </label>
        <label className="space-y-1 text-sm">
          <span className="font-medium">风险等级</span>
          <select
            aria-label="风险等级"
            className="h-9 w-full rounded-md border bg-background px-3"
            value={form.risk_level}
            onChange={(event) => setForm({ ...form, risk_level: event.target.value })}
          >
            {RISKS.map((risk) => (
              <option key={risk} value={risk}>
                {risk}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span className="font-medium">身份等级（可选）</span>
          <select
            aria-label="身份等级"
            className="h-9 w-full rounded-md border bg-background px-3"
            value={form.identity_level}
            onChange={(event) => setForm({ ...form, identity_level: event.target.value })}
          >
            <option value="">不要求</option>
            {IDENTITIES.map((level) => (
              <option key={level} value={level}>
                {level}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span className="font-medium">超时（毫秒）</span>
          <input
            aria-label="超时"
            type="number"
            className="h-9 w-full rounded-md border bg-background px-3"
            value={form.timeout_ms}
            onChange={(event) => setForm({ ...form, timeout_ms: event.target.value })}
          />
        </label>
        <label className="space-y-1 text-sm">
          <span className="font-medium">响应字段（逗号分隔）</span>
          <input
            aria-label="响应字段"
            className="h-9 w-full rounded-md border bg-background px-3"
            value={form.response_fields}
            onChange={(event) => setForm({ ...form, response_fields: event.target.value })}
          />
        </label>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={form.ownership_required}
          onChange={(event) =>
            setForm({ ...form, ownership_required: event.target.checked })
          }
        />
        要求资源归属校验
      </label>
      <label className="block space-y-1 text-sm">
        <span className="font-medium">请求 Schema（JSON）</span>
        <Textarea
          aria-label="请求 Schema"
          value={form.request_schema}
          onChange={(event) => setForm({ ...form, request_schema: event.target.value })}
        />
      </label>
      <label className="block space-y-1 text-sm">
        <span className="font-medium">响应 Schema（JSON）</span>
        <Textarea
          aria-label="响应 Schema"
          value={form.response_schema}
          onChange={(event) => setForm({ ...form, response_schema: event.target.value })}
        />
      </label>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {created && (
        <p role="status" className="rounded-md border p-3 text-sm">
          已创建版本 {created.versionNo} · {created.checksum}
        </p>
      )}
      <Button size="sm" onClick={submit} disabled={createVersion.isPending}>
        {createVersion.isPending ? '创建中…' : '创建版本'}
      </Button>
    </section>
  );
}

function TestForm({ toolId }: { toolId: string }) {
  const api = useApi();
  const test = useTestTool(api, toolId);
  const [params, setParams] = useState('{}');
  const [actionRef, setActionRef] = useState('tool-test');
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<string | null>(null);

  const submit = () => {
    setError(null);
    let parsed: unknown;
    try {
      parsed = JSON.parse(params);
    } catch {
      setError('参数不是合法 JSON');
      return;
    }
    void test
      .mutateAsync({
        params: parsed as Record<string, never>,
        business_action_ref: actionRef.trim() || 'tool-test',
      })
      .then(
        (value) => setResult(JSON.stringify(value)),
        (err: unknown) => {
          if (err instanceof ApiError && err.code === 'TOOL_TIMEOUT_UNKNOWN') {
            setError('结果未知（TIMEOUT_UNKNOWN），请人工核查，系统不会自动重试');
            return;
          }
          setError(err instanceof ApiError ? err.message : '测试失败');
        },
      );
  };

  return (
    <section className="space-y-3">
      <h3 className="text-base font-semibold">测试工具</h3>
      <label className="block space-y-1 text-sm">
        <span className="font-medium">参数（JSON）</span>
        <Textarea
          aria-label="测试参数"
          value={params}
          onChange={(event) => setParams(event.target.value)}
        />
      </label>
      <label className="block space-y-1 text-sm">
        <span className="font-medium">业务动作引用</span>
        <input
          aria-label="业务动作引用"
          className="h-9 w-full rounded-md border bg-background px-3"
          value={actionRef}
          onChange={(event) => setActionRef(event.target.value)}
        />
      </label>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {result && (
        <pre className="overflow-auto rounded-md border p-3 text-xs">{result}</pre>
      )}
      <Button size="sm" variant="outline" onClick={submit} disabled={test.isPending}>
        {test.isPending ? '执行中…' : '执行测试'}
      </Button>
    </section>
  );
}

function CredentialsPanel({ toolId, canManage }: { toolId: string; canManage: boolean }) {
  const api = useApi();
  const credentials = useToolCredentials(api, toolId, true);
  const createCredential = useCreateToolCredential(api, toolId);
  const revokeCredential = useRevokeToolCredential(api, toolId);
  const [revoking, setRevoking] = useState<ToolCredential | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    secret: '',
    header_name: 'Authorization',
    header_prefix: 'Bearer ',
    allowed_host: '',
  });

  const columns: ColumnDef<ToolCredential, unknown>[] = [
    { accessorKey: 'mask', header: '凭证' },
    {
      accessorKey: 'status',
      header: '状态',
      cell: ({ getValue }) => <Badge variant="outline">{String(getValue())}</Badge>,
    },
    {
      id: 'host',
      header: '允许域名',
      cell: ({ row }) => row.original.allowedHost || '—',
    },
    {
      id: 'lastUsedAt',
      header: '最后使用',
      cell: ({ row }) =>
        row.original.lastUsedAt
          ? new Date(row.original.lastUsedAt).toLocaleString()
          : '—',
    },
    {
      id: 'actions',
      header: '操作',
      cell: ({ row }) =>
        canManage && row.original.status !== 'revoked' ? (
          <Button variant="destructive" size="sm" onClick={() => setRevoking(row.original)}>
            吊销
          </Button>
        ) : null,
    },
  ];

  return (
    <section className="space-y-3">
      <h3 className="text-base font-semibold">凭证</h3>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}

      {canManage && (
        <div className="grid gap-3 rounded-lg border p-4 md:grid-cols-2">
          <label className="space-y-1 text-sm">
            <span className="font-medium">Secret</span>
            <input
              aria-label="凭证 Secret"
              type="password"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={form.secret}
              onChange={(event) => setForm({ ...form, secret: event.target.value })}
            />
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">允许域名</span>
            <input
              aria-label="允许域名"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={form.allowed_host}
              onChange={(event) => setForm({ ...form, allowed_host: event.target.value })}
              placeholder="api.example.com"
            />
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">Header 名称</span>
            <input
              aria-label="Header 名称"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={form.header_name}
              onChange={(event) => setForm({ ...form, header_name: event.target.value })}
            />
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">Header 前缀</span>
            <input
              aria-label="Header 前缀"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={form.header_prefix}
              onChange={(event) => setForm({ ...form, header_prefix: event.target.value })}
            />
          </label>
          <div className="md:col-span-2">
            <Button
              size="sm"
              disabled={
                !form.secret.trim() ||
                !form.allowed_host.trim() ||
                createCredential.isPending
              }
              onClick={() => {
                setError(null);
                void createCredential
                  .mutateAsync({
                    secret: form.secret,
                    header_name: form.header_name,
                    header_prefix: form.header_prefix,
                    allowed_host: form.allowed_host.trim(),
                  })
                  .then(
                    () => setForm({ ...form, secret: '' }),
                    (err: unknown) =>
                      setError(err instanceof ApiError ? err.message : '创建凭证失败'),
                  );
              }}
            >
              创建凭证
            </Button>
          </div>
        </div>
      )}

      {credentials.isPending ? (
        <PageLoading message="正在加载凭证…" />
      ) : credentials.isError ? (
        <PageError
          message={
            credentials.error instanceof ApiError ? credentials.error.message : '凭证加载失败'
          }
          onRetry={() => void credentials.refetch()}
        />
      ) : (
        <DataTable
          columns={columns}
          data={credentials.data ?? []}
          emptyMessage="暂无凭证"
        />
      )}

      <ConfirmDialog
        open={revoking !== null}
        title="吊销凭证？"
        description={revoking ? `将立即吊销「${revoking.mask}」。` : undefined}
        confirmLabel="吊销"
        onCancel={() => setRevoking(null)}
        onConfirm={() => {
          if (!revoking) {
            return;
          }
          const id = revoking.id;
          setRevoking(null);
          void revokeCredential.mutateAsync(id).catch((err: unknown) => {
            setError(err instanceof ApiError ? err.message : '吊销失败');
          });
        }}
      />
    </section>
  );
}
