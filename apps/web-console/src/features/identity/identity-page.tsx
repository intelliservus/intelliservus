import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useSession } from '@/app/session';
import { DataTable } from '@/components/data-table/data-table';
import { ConfirmDialog } from '@/components/feedback/confirm-dialog';
import { PageEmpty, PageError, PageLoading } from '@/components/feedback/page-state';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import type { IdentityConfig, IdentityLink } from '@/features/identity/identity-api';
import {
  useIdentityConfig,
  useIdentityLinks,
  useRevokeIdentityLink,
  useSaveIdentityConfig,
} from '@/features/identity/identity-hooks';
import { WorkspacePicker } from '@/features/workspaces/workspace-picker';

export function IdentityPage() {
  const [workspaceId, setWorkspaceId] = useState('');

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">身份</h1>
        <p className="text-sm text-muted-foreground">
          配置企业 issuer 与 Widget 密钥，查看并吊销客户身份链接。
        </p>
      </header>

      <WorkspacePicker value={workspaceId} onChange={setWorkspaceId} />

      {workspaceId ? (
        <IdentityPanel workspaceId={workspaceId} />
      ) : (
        <PageEmpty title="尚未选择工作空间" description="选择工作空间后管理身份配置。" />
      )}
    </section>
  );
}

function IdentityPanel({ workspaceId }: { workspaceId: string }) {
  const api = useApi();
  const session = useSession();
  const config = useIdentityConfig(api, workspaceId);
  const links = useIdentityLinks(api, workspaceId);
  const [configSaved, setConfigSaved] = useState(false);

  const canManage =
    session.status === 'authenticated' && session.permissions.includes('identity:manage');

  return (
    <div className="space-y-4">
      {configSaved && (
        <p role="status" className="rounded-md border p-3 text-sm">
          身份配置已保存
        </p>
      )}
      {config.isPending ? (
        <PageLoading message="正在加载身份配置…" />
      ) : config.isError ? (
        <PageError
          message={config.error instanceof ApiError ? config.error.message : '身份配置加载失败'}
          onRetry={() => void config.refetch()}
        />
      ) : (
        <IdentityConfigForm
          key={JSON.stringify(config.data)}
          workspaceId={workspaceId}
          config={config.data}
          canManage={canManage}
          onSaved={() => setConfigSaved(true)}
        />
      )}

      <IdentityLinks
        workspaceId={workspaceId}
        canManage={canManage}
        links={links}
      />
    </div>
  );
}

type IssuerRow = { issuer: string; jwksUrl: string };

function IdentityConfigForm({
  workspaceId,
  config,
  canManage,
  onSaved,
}: {
  workspaceId: string;
  config: IdentityConfig;
  canManage: boolean;
  onSaved: () => void;
}) {
  const api = useApi();
  const saveConfig = useSaveIdentityConfig(api, workspaceId);
  const [issuers, setIssuers] = useState<IssuerRow[]>(() =>
    config.issuers.map((issuer) => ({
      issuer: issuer.issuer,
      jwksUrl: issuer.jwksUrl,
    })),
  );
  const [secrets, setSecrets] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  return (
    <Card>
      <CardHeader>
        <CardTitle>身份配置</CardTitle>
        <CardDescription>
          保存会以当前 issuer 列表为准；移除即停用。Widget 密钥只写不回显。
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {error && <PageError message={error} />}

        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-semibold">企业 issuer</h3>
            {canManage && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setIssuers([...issuers, { issuer: '', jwksUrl: '' }])}
              >
                添加 issuer
              </Button>
            )}
          </div>
          {issuers.length === 0 && (
            <p className="text-sm text-muted-foreground">暂未配置企业 issuer。</p>
          )}
          {issuers.map((row, index) => (
            <div key={index} className="grid gap-3 md:grid-cols-[1fr_2fr_auto]">
              <input
                aria-label={`issuer ${index + 1}`}
                className="h-9 rounded-md border bg-background px-3 text-sm"
                placeholder="issuer"
                value={row.issuer}
                disabled={!canManage}
                onChange={(event) => {
                  const next = [...issuers];
                  next[index] = { ...row, issuer: event.target.value };
                  setIssuers(next);
                }}
              />
              <input
                aria-label={`JWKS URL ${index + 1}`}
                className="h-9 rounded-md border bg-background px-3 text-sm"
                placeholder="https://issuer.example.com/.well-known/jwks.json"
                value={row.jwksUrl}
                disabled={!canManage}
                onChange={(event) => {
                  const next = [...issuers];
                  next[index] = { ...row, jwksUrl: event.target.value };
                  setIssuers(next);
                }}
              />
              {canManage && (
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={() => setIssuers(issuers.filter((_, i) => i !== index))}
                >
                  删除
                </Button>
              )}
            </div>
          ))}
        </section>

        <section className="space-y-3">
          <h3 className="text-base font-semibold">Widget 密钥</h3>
          {config.widgetSecrets.length === 0 && (
            <p className="text-sm text-muted-foreground">当前工作空间没有渠道。</p>
          )}
          {config.widgetSecrets.map((item) => (
            <div
              key={item.channelId}
              className="grid items-center gap-3 rounded-md border p-3 md:grid-cols-[1fr_2fr_auto]"
            >
              <span className="font-mono text-xs">{item.channelId}</span>
              <input
                aria-label={`Widget 密钥 ${item.channelId}`}
                type="password"
                className="h-9 rounded-md border bg-background px-3 text-sm"
                placeholder={item.configured ? '输入新密钥以轮换' : '输入密钥'}
                value={secrets[item.channelId] ?? ''}
                disabled={!canManage}
                onChange={(event) =>
                  setSecrets({ ...secrets, [item.channelId]: event.target.value })
                }
              />
              <Badge variant={item.configured ? 'secondary' : 'outline'}>
                {item.configured ? '已配置' : '未配置'}
              </Badge>
            </div>
          ))}
        </section>

        {canManage && (
          <Button
            disabled={saveConfig.isPending}
            onClick={() => {
              setError(null);
              const widgetSecrets = Object.entries(secrets)
                .filter(([, secret]) => secret.trim())
                .map(([channelId, secret]) => ({ channel_id: channelId, secret }));
              void saveConfig
                .mutateAsync({
                  issuers: issuers.map((row) => ({
                    issuer: row.issuer.trim(),
                    jwks_url: row.jwksUrl.trim(),
                    algorithms: ['ES256'],
                  })),
                  widget_secrets: widgetSecrets,
                })
                .then(
                  () => {
                    onSaved();
                    setSecrets({});
                  },
                  (err: unknown) =>
                    setError(err instanceof ApiError ? err.message : '保存身份配置失败'),
                );
            }}
          >
            {saveConfig.isPending ? '保存中…' : '保存配置'}
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

function IdentityLinks({
  workspaceId,
  canManage,
  links,
}: {
  workspaceId: string;
  canManage: boolean;
  links: ReturnType<typeof useIdentityLinks>;
}) {
  const api = useApi();
  const revokeLink = useRevokeIdentityLink(api, workspaceId);
  const [revoking, setRevoking] = useState<IdentityLink | null>(null);
  const [error, setError] = useState<string | null>(null);

  const columns: ColumnDef<IdentityLink, unknown>[] = [
    { accessorKey: 'contactId', header: '联系人' },
    {
      accessorKey: 'source',
      header: '来源',
      cell: ({ getValue }) => String(getValue()),
    },
    {
      id: 'identity',
      header: '客户身份',
      cell: ({ row }) => row.original.customerIdentityId || '—',
    },
    {
      accessorKey: 'status',
      header: '状态',
      cell: ({ getValue }) => <Badge variant="outline">{String(getValue())}</Badge>,
    },
    {
      accessorKey: 'expiresAt',
      header: '过期时间',
      cell: ({ getValue }) =>
        getValue() ? new Date(String(getValue())).toLocaleString() : '—',
    },
    {
      id: 'actions',
      header: '操作',
      cell: ({ row }) =>
        canManage && row.original.status === 'active' ? (
          <Button variant="destructive" size="sm" onClick={() => setRevoking(row.original)}>
            吊销
          </Button>
        ) : null,
    },
  ];

  return (
    <Card>
      <CardHeader>
        <CardTitle>身份链接</CardTitle>
        <CardDescription>运行时验证产生；可在此吊销。</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {error && <PageError message={error} />}
        {links.isPending ? (
          <PageLoading message="正在加载身份链接…" />
        ) : links.isError ? (
          <PageError
            message={links.error instanceof ApiError ? links.error.message : '身份链接加载失败'}
            onRetry={() => void links.refetch()}
          />
        ) : (
          <DataTable
            columns={columns}
            data={links.data ?? []}
            emptyMessage="暂无身份链接"
          />
        )}
      </CardContent>

      <ConfirmDialog
        open={revoking !== null}
        title="吊销身份链接？"
        description={revoking ? `将吊销联系人「${revoking.contactId}」的身份链接。` : undefined}
        confirmLabel="吊销"
        onCancel={() => setRevoking(null)}
        onConfirm={() => {
          if (!revoking) {
            return;
          }
          const id = revoking.id;
          setRevoking(null);
          setError(null);
          void revokeLink.mutateAsync(id).catch((err: unknown) => {
            setError(err instanceof ApiError ? err.message : '吊销失败');
          });
        }}
      />
    </Card>
  );
}
