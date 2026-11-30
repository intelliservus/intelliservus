import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useSession } from '@/app/session';
import { DataTable } from '@/components/data-table/data-table';
import { PageError, PageLoading } from '@/components/feedback/page-state';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import type { ModelConfigEntry, ModelProvider } from '@/features/models/models-api';
import {
  useCreateModelConfig,
  useCreateModelProvider,
  useModelConfigs,
  useModelProviders,
} from '@/features/models/models-hooks';

export function ModelsPage() {
  const session = useSession();
  if (session.status !== 'authenticated' || session.scope !== 'platform') {
    return <PageError message="模型配置仅对平台管理员开放。" />;
  }
  return <ModelsContent />;
}

function ModelsContent() {
  const api = useApi();
  const session = useSession();
  const providers = useModelProviders(api);
  const configs = useModelConfigs(api);

  const canManage =
    session.status === 'authenticated' && session.permissions.includes('model:manage');
  const activeProviders = (providers.data ?? []).filter(
    (provider) => provider.status === 'active',
  );

  const providerColumns: ColumnDef<ModelProvider, unknown>[] = [
    { accessorKey: 'name', header: '名称' },
    { accessorKey: 'kind', header: '类型' },
    { accessorKey: 'baseUrl', header: 'Base URL' },
    {
      id: 'mask',
      header: 'API Key',
      cell: ({ row }) => row.original.apiKeyMask || '—',
    },
    {
      accessorKey: 'status',
      header: '状态',
      cell: ({ getValue }) => <Badge variant="outline">{String(getValue())}</Badge>,
    },
  ];

  const configColumns: ColumnDef<ModelConfigEntry, unknown>[] = [
    { accessorKey: 'name', header: '名称' },
    {
      id: 'provider',
      header: '供应商',
      cell: ({ row }) =>
        (providers.data ?? []).find((provider) => provider.id === row.original.providerId)
          ?.name ?? row.original.providerId,
    },
    { accessorKey: 'modelName', header: '模型' },
    {
      id: 'params',
      header: '参数',
      cell: ({ row }) =>
        `temperature ${row.original.temperature} · max ${row.original.maxTokens}`,
    },
    {
      accessorKey: 'status',
      header: '状态',
      cell: ({ getValue }) => <Badge variant="outline">{String(getValue())}</Badge>,
    },
  ];

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">模型</h1>
        <p className="text-sm text-muted-foreground">
          管理平台级模型供应商与模型配置。
        </p>
      </header>

      {canManage && <ProviderForm />}

      {providers.isPending ? (
        <PageLoading message="正在加载供应商…" />
      ) : providers.isError ? (
        <PageError
          message={providers.error instanceof ApiError ? providers.error.message : '供应商加载失败'}
          onRetry={() => void providers.refetch()}
        />
      ) : (
        <DataTable
          columns={providerColumns}
          data={providers.data ?? []}
          emptyMessage="暂无供应商"
        />
      )}

      {canManage && <ConfigForm providers={activeProviders} />}

      {configs.isPending ? (
        <PageLoading message="正在加载模型配置…" />
      ) : configs.isError ? (
        <PageError
          message={configs.error instanceof ApiError ? configs.error.message : '模型配置加载失败'}
          onRetry={() => void configs.refetch()}
        />
      ) : (
        <DataTable
          columns={configColumns}
          data={configs.data ?? []}
          emptyMessage="暂无模型配置"
        />
      )}
    </section>
  );
}

function ProviderForm() {
  const api = useApi();
  const createProvider = useCreateModelProvider(api);
  const [form, setForm] = useState({
    name: '',
    kind: 'anthropic',
    baseUrl: 'https://api.anthropic.com',
    apiKey: '',
  });
  const [error, setError] = useState<string | null>(null);

  return (
    <Card>
      <CardHeader>
        <CardTitle>创建供应商</CardTitle>
        <CardDescription>API key 只保存密文，列表只显示掩码。</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <div className="grid gap-3 md:grid-cols-2">
          <label className="space-y-1 text-sm">
            <span className="font-medium">名称</span>
            <input
              aria-label="供应商名称"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={form.name}
              onChange={(event) => setForm({ ...form, name: event.target.value })}
            />
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">类型</span>
            <select
              aria-label="供应商类型"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={form.kind}
              onChange={(event) => setForm({ ...form, kind: event.target.value })}
            >
              <option value="anthropic">anthropic</option>
              <option value="openai">openai</option>
            </select>
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">Base URL</span>
            <input
              aria-label="Base URL"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={form.baseUrl}
              onChange={(event) => setForm({ ...form, baseUrl: event.target.value })}
            />
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">API Key</span>
            <input
              aria-label="API Key"
              type="password"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={form.apiKey}
              onChange={(event) => setForm({ ...form, apiKey: event.target.value })}
            />
          </label>
        </div>
        <Button
          size="sm"
          disabled={!form.name.trim() || !form.baseUrl.trim() || !form.apiKey.trim()}
          onClick={() => {
            setError(null);
            void createProvider
              .mutateAsync({
                name: form.name.trim(),
                kind: form.kind as 'anthropic' | 'openai',
                baseUrl: form.baseUrl.trim(),
                apiKey: form.apiKey,
              })
              .then(
                () => setForm({ ...form, name: '', apiKey: '' }),
                (err: unknown) =>
                  setError(err instanceof ApiError ? err.message : '创建供应商失败'),
              );
          }}
        >
          创建供应商
        </Button>
      </CardContent>
    </Card>
  );
}

function ConfigForm({ providers }: { providers: ModelProvider[] }) {
  const api = useApi();
  const createConfig = useCreateModelConfig(api);
  const [form, setForm] = useState({
    name: '',
    providerId: '',
    modelName: '',
    temperature: '0.2',
    maxTokens: '1024',
  });
  const [error, setError] = useState<string | null>(null);
  const providerId = form.providerId || providers[0]?.id || '';

  return (
    <Card>
      <CardHeader>
        <CardTitle>创建模型配置</CardTitle>
        <CardDescription>引用启用中的供应商与模型名。</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <div className="grid gap-3 md:grid-cols-2">
          <label className="space-y-1 text-sm">
            <span className="font-medium">名称</span>
            <input
              aria-label="配置名称"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={form.name}
              onChange={(event) => setForm({ ...form, name: event.target.value })}
            />
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">供应商</span>
            <select
              aria-label="配置供应商"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={providerId}
              onChange={(event) => setForm({ ...form, providerId: event.target.value })}
            >
              {providers.length === 0 && <option value="">暂无启用供应商</option>}
              {providers.map((provider) => (
                <option key={provider.id} value={provider.id}>
                  {provider.name}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">模型名</span>
            <input
              aria-label="模型名"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={form.modelName}
              onChange={(event) => setForm({ ...form, modelName: event.target.value })}
            />
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">Temperature</span>
            <input
              aria-label="Temperature"
              type="number"
              step="0.1"
              min="0"
              max="2"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={form.temperature}
              onChange={(event) => setForm({ ...form, temperature: event.target.value })}
            />
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">Max Tokens</span>
            <input
              aria-label="Max Tokens"
              type="number"
              min="1"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={form.maxTokens}
              onChange={(event) => setForm({ ...form, maxTokens: event.target.value })}
            />
          </label>
        </div>
        <Button
          size="sm"
          disabled={!form.name.trim() || !providerId || !form.modelName.trim()}
          onClick={() => {
            setError(null);
            void createConfig
              .mutateAsync({
                name: form.name.trim(),
                providerId,
                modelName: form.modelName.trim(),
                temperature: Number(form.temperature),
                maxTokens: Number(form.maxTokens),
              })
              .then(
                () => setForm({ ...form, name: '', modelName: '' }),
                (err: unknown) =>
                  setError(err instanceof ApiError ? err.message : '创建配置失败'),
              );
          }}
        >
          创建配置
        </Button>
      </CardContent>
    </Card>
  );
}
