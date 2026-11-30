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
import type {
  DocumentVersion,
  KnowledgeBase,
  KnowledgeDocument,
} from '@/features/knowledge/knowledge-api';
import {
  useCreateKnowledgeBase,
  useDocumentVersions,
  useIngestFile,
  useIngestUrl,
  useKnowledgeBases,
  useKnowledgeDocuments,
  usePublishKnowledgeBase,
} from '@/features/knowledge/knowledge-hooks';
import { WorkspacePicker } from '@/features/workspaces/workspace-picker';

export function KnowledgePage() {
  const [workspaceId, setWorkspaceId] = useState('');

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">知识库</h1>
        <p className="text-sm text-muted-foreground">
          摄取文档、查看版本并发布知识库快照。
        </p>
      </header>

      <WorkspacePicker value={workspaceId} onChange={setWorkspaceId} />

      {workspaceId ? (
        <KnowledgePanel workspaceId={workspaceId} />
      ) : (
        <PageEmpty title="尚未选择工作空间" description="选择工作空间后管理知识库。" />
      )}
    </section>
  );
}

function KnowledgePanel({ workspaceId }: { workspaceId: string }) {
  const api = useApi();
  const session = useSession();
  const bases = useKnowledgeBases(api, workspaceId);
  const createBase = useCreateKnowledgeBase(api, workspaceId);
  const [selected, setSelected] = useState<KnowledgeBase | null>(null);

  const canManage =
    session.status === 'authenticated' && session.permissions.includes('knowledge:manage');

  const columns: ColumnDef<KnowledgeBase, unknown>[] = [
    { accessorKey: 'name', header: '名称' },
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
            <CardTitle>创建知识库</CardTitle>
            <CardDescription>创建后可上传文件或抓取网页。</CardDescription>
          </CardHeader>
          <CardContent>
            <NameForm
              label="知识库名称"
              submitLabel="创建知识库"
              placeholder="例如：产品手册"
              onSubmit={async (name) => {
                await createBase.mutateAsync(name);
              }}
            />
          </CardContent>
        </Card>
      )}

      {bases.isPending ? (
        <PageLoading message="正在加载知识库…" />
      ) : bases.isError ? (
        <PageError
          message={bases.error instanceof ApiError ? bases.error.message : '知识库加载失败'}
          onRetry={() => void bases.refetch()}
        />
      ) : (
        <DataTable
          columns={columns}
          data={bases.data ?? []}
          emptyMessage="暂无知识库"
        />
      )}

      {selected && (
        <DocumentsPanel
          kb={selected}
          canManage={canManage}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}

function DocumentsPanel({
  kb,
  canManage,
  onClose,
}: {
  kb: KnowledgeBase;
  canManage: boolean;
  onClose: () => void;
}) {
  const api = useApi();
  const documents = useKnowledgeDocuments(api, kb.id);
  const ingestFile = useIngestFile(api, kb.id);
  const ingestUrl = useIngestUrl(api, kb.id);
  const publish = usePublishKnowledgeBase(api, kb.id);
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState('');
  const [urlName, setUrlName] = useState('');
  const [expanded, setExpanded] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [published, setPublished] = useState<{ versionNo: number; publishedAt: string } | null>(
    null,
  );
  const [confirmPublish, setConfirmPublish] = useState(false);

  const columns: ColumnDef<KnowledgeDocument, unknown>[] = [
    { accessorKey: 'name', header: '文档' },
    {
      accessorKey: 'sourceType',
      header: '来源',
      cell: ({ getValue }) => (getValue() === 'url' ? '网页' : '文件'),
    },
    {
      accessorKey: 'status',
      header: '状态',
      cell: ({ getValue }) => <Badge variant="outline">{String(getValue())}</Badge>,
    },
    {
      id: 'latest',
      header: '最新版本',
      cell: ({ row }) => row.original.latestVersionNo ?? '—',
    },
    {
      id: 'actions',
      header: '操作',
      cell: ({ row }) => (
        <Button
          variant="outline"
          size="sm"
          onClick={() => setExpanded(expanded === row.original.id ? null : row.original.id)}
        >
          {expanded === row.original.id ? '收起版本' : '版本'}
        </Button>
      ),
    },
  ];

  return (
    <Card>
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1">
            <CardTitle>{kb.name}</CardTitle>
            <CardDescription>文档、版本与发布快照。</CardDescription>
          </div>
          <Button variant="ghost" size="sm" onClick={onClose}>
            关闭
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {actionError && <PageError message={actionError} />}
        {published && (
          <p role="status" className="rounded-md border p-3 text-sm">
            已发布版本 {published.versionNo} · {published.publishedAt}
          </p>
        )}

        {canManage && (
          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2 rounded-lg border p-4">
              <p className="text-sm font-medium">上传文件</p>
              <input
                aria-label="选择文件"
                type="file"
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              />
              <Button
                size="sm"
                disabled={!file || ingestFile.isPending}
                onClick={() => {
                  if (!file) {
                    return;
                  }
                  setActionError(null);
                  void ingestFile.mutateAsync(file).then(
                    () => setFile(null),
                    (error: unknown) =>
                      setActionError(
                        error instanceof ApiError ? error.message : '文件摄取失败',
                      ),
                  );
                }}
              >
                上传并摄取
              </Button>
            </div>

            <div className="space-y-2 rounded-lg border p-4">
              <p className="text-sm font-medium">从 URL 摄取</p>
              <input
                aria-label="文档 URL"
                className="h-9 w-full rounded-md border bg-background px-3 text-sm"
                value={url}
                onChange={(event) => setUrl(event.target.value)}
                placeholder="https://example.com/doc"
              />
              <input
                aria-label="文档名称（可选）"
                className="h-9 w-full rounded-md border bg-background px-3 text-sm"
                value={urlName}
                onChange={(event) => setUrlName(event.target.value)}
                placeholder="文档名称（可选）"
              />
              <Button
                size="sm"
                variant="outline"
                disabled={!url.trim() || ingestUrl.isPending}
                onClick={() => {
                  setActionError(null);
                  void ingestUrl
                    .mutateAsync({ url: url.trim(), name: urlName.trim() || undefined })
                    .then(
                      () => {
                        setUrl('');
                        setUrlName('');
                      },
                      (error: unknown) =>
                        setActionError(
                          error instanceof ApiError ? error.message : 'URL 摄取失败',
                        ),
                    );
                }}
              >
                摄取 URL
              </Button>
            </div>
          </div>
        )}

        <div className="flex justify-end">
          {canManage && (
            <Button size="sm" onClick={() => setConfirmPublish(true)} disabled={publish.isPending}>
              发布知识库
            </Button>
          )}
        </div>

        {documents.isPending ? (
          <PageLoading message="正在加载文档…" />
        ) : documents.isError ? (
          <PageError
            message={documents.error instanceof ApiError ? documents.error.message : '文档加载失败'}
            onRetry={() => void documents.refetch()}
          />
        ) : (
          <DataTable
            columns={columns}
            data={documents.data ?? []}
            emptyMessage="暂无文档"
          />
        )}

        {expanded && <DocumentVersions documentId={expanded} />}
      </CardContent>

      <ConfirmDialog
        open={confirmPublish}
        title="发布知识库？"
        description="将把当前所有 ready 文档版本冻结为新的知识库快照。"
        confirmLabel="发布"
        onCancel={() => setConfirmPublish(false)}
        onConfirm={() => {
          setConfirmPublish(false);
          setActionError(null);
          void publish.mutateAsync().then(
            (version) =>
              setPublished({
                versionNo: version.versionNo,
                publishedAt: new Date(version.publishedAt).toLocaleString(),
              }),
            (error: unknown) =>
              setActionError(error instanceof ApiError ? error.message : '发布失败'),
          );
        }}
      />
    </Card>
  );
}

function DocumentVersions({ documentId }: { documentId: string }) {
  const api = useApi();
  const versions = useDocumentVersions(api, documentId, true);

  if (versions.isPending) {
    return <PageLoading message="正在加载版本…" />;
  }
  if (versions.isError) {
    return (
      <PageError
        message={versions.error instanceof ApiError ? versions.error.message : '版本加载失败'}
        onRetry={() => void versions.refetch()}
      />
    );
  }
  if (!versions.data?.length) {
    return <PageEmpty title="暂无版本" />;
  }

  return (
    <div className="space-y-2">
      {versions.data.map((version: DocumentVersion) => (
        <div
          key={version.id}
          className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3 text-sm"
        >
          <span>版本 {version.versionNo}</span>
          <Badge variant="outline">{version.status}</Badge>
          <span className="text-muted-foreground">{version.checksum}</span>
        </div>
      ))}
    </div>
  );
}
