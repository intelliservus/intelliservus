import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { FormProvider, useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Link, useParams } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useSession } from '@/app/session';
import { DataTable } from '@/components/data-table/data-table';
import { ConfirmDialog } from '@/components/feedback/confirm-dialog';
import { PageError, PageLoading } from '@/components/feedback/page-state';
import { FormField } from '@/components/form/form-field';
import { applyServerFieldErrors } from '@/components/form/server-errors';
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
  Agent,
  AgentSnapshot,
  AgentVersion,
} from '@/features/agents/agents-api';
import { AgentBindingCard } from '@/features/agents/agent-binding-card';
import {
  useAgent,
  useAgentVersions,
  useCreateAgentVersion,
  usePublishAgent,
  useRollbackAgent,
  useUpdateAgent,
} from '@/features/agents/agents-hooks';

const draftSchema = z.object({
  instructions: z.string().min(1, '请输入 Agent 指令').max(20000, '最多 20000 个字符'),
  sop: z.string().optional(),
  model: z.object({
    provider: z.string().optional(),
    name: z.string().optional(),
    temperature: z.number().min(0).max(2),
    max_tokens: z.number().int().min(1).max(200000),
  }),
  autonomy: z.enum(['A0', 'A1', 'A2']),
  handoff_policy: z.object({
    timeout_minutes: z.number().int().min(1).max(1440),
    offline_message: z.string().optional(),
  }),
});

type DraftValues = z.infer<typeof draftSchema>;

function toDefaults(snapshot: AgentSnapshot): DraftValues {
  return {
    instructions: snapshot.instructions ?? '',
    sop: snapshot.sop ?? '',
    model: {
      provider: snapshot.model?.provider ?? '',
      name: snapshot.model?.name ?? '',
      temperature: snapshot.model?.temperature ?? 0.2,
      max_tokens: snapshot.model?.max_tokens ?? 1024,
    },
    autonomy: snapshot.autonomy ?? 'A0',
    handoff_policy: {
      timeout_minutes: snapshot.handoff_policy?.timeout_minutes ?? 30,
      offline_message: snapshot.handoff_policy?.offline_message ?? '',
    },
  };
}

export function AgentDetailPage() {
  const api = useApi();
  const session = useSession();
  const { agentId = '' } = useParams();
  const agent = useAgent(api, agentId);
  const versions = useAgentVersions(api, agentId);
  const updateAgent = useUpdateAgent(api, agentId);
  const createVersion = useCreateAgentVersion(api, agentId);
  const publish = usePublishAgent(api, agentId);
  const rollback = useRollbackAgent(api, agentId);
  const [actionError, setActionError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<
    { action: 'publish' | 'rollback' | 'archive'; versionId?: string } | null
  >(null);

  const canManage =
    session.status === 'authenticated' && session.permissions.includes('agent:manage');

  const versionColumns: ColumnDef<AgentVersion, unknown>[] = [
    { accessorKey: 'versionNo', header: '版本' },
    {
      id: 'active',
      header: '状态',
      cell: ({ row }) =>
        row.original.active ? (
          <Badge>生效中</Badge>
        ) : (
          <span className="text-sm text-muted-foreground">历史</span>
        ),
    },
    {
      accessorKey: 'createdAt',
      header: '创建时间',
      cell: ({ getValue }) => new Date(String(getValue())).toLocaleString(),
    },
    {
      id: 'actions',
      header: '操作',
      cell: ({ row }) =>
        canManage && !row.original.active ? (
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setConfirm({ action: 'publish', versionId: row.original.id })}
            >
              发布
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setConfirm({ action: 'rollback', versionId: row.original.id })}
            >
              回滚
            </Button>
          </div>
        ) : null,
    },
  ];

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <Link className="text-sm text-muted-foreground hover:underline" to="/agents">
          返回 Agent 列表
        </Link>
        <h1 className="text-xl font-semibold tracking-tight">
          {agent.data?.name ?? 'Agent 详情'}
        </h1>
      </header>

      {agent.isPending ? (
        <PageLoading message="正在加载 Agent…" />
      ) : agent.isError ? (
        <PageError
          message={agent.error instanceof ApiError ? agent.error.message : 'Agent 加载失败'}
          onRetry={() => void agent.refetch()}
        />
      ) : (
        <>
          {actionError && <PageError message={actionError} />}

          <Card>
            <CardHeader>
              <CardTitle>草稿</CardTitle>
              <CardDescription>
                {agent.data.status === 'active' ? '启用中' : '已归档'} · 保存后需创建版本并发布才会生效。
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <AgentDraftForm
                agent={agent.data}
                canManage={canManage}
                onSave={async (values) => {
                  setActionError(null);
                  await updateAgent.mutateAsync({
                    instructions: values.instructions,
                    sop: values.sop?.trim() || null,
                    model: {
                      provider: values.model.provider?.trim() || null,
                      name: values.model.name?.trim() || null,
                      temperature: values.model.temperature,
                      max_tokens: values.model.max_tokens,
                    },
                    autonomy: values.autonomy,
                    handoff_policy: {
                      timeout_minutes: values.handoff_policy.timeout_minutes,
                      offline_message:
                        values.handoff_policy.offline_message?.trim() || null,
                    },
                  });
                }}
              />
              {canManage && (
                <Button
                  variant={agent.data.status === 'active' ? 'destructive' : 'outline'}
                  size="sm"
                  onClick={() =>
                    agent.data.status === 'active'
                      ? setConfirm({ action: 'archive' })
                      : void updateAgent.mutateAsync({ status: 'active' }).catch((error) => {
                          setActionError(
                            error instanceof ApiError ? error.message : '状态更新失败',
                          );
                        })
                  }
                >
                  {agent.data.status === 'active' ? '归档 Agent' : '恢复 Agent'}
                </Button>
              )}
            </CardContent>
          </Card>

          <AgentBindingCard
            agent={agent.data}
            agentId={agentId}
            canManage={canManage}
          />

          <Card>
            <CardHeader>
              <CardTitle>版本</CardTitle>
              <CardDescription>创建版本会冻结当前草稿。</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {canManage && agent.data.status === 'active' && (
                <Button
                  size="sm"
                  disabled={createVersion.isPending}
                  onClick={() =>
                    void createVersion.mutateAsync().catch((error) => {
                      setActionError(
                        error instanceof ApiError ? error.message : '创建版本失败',
                      );
                    })
                  }
                >
                  创建版本
                </Button>
              )}

              {versions.isPending ? (
                <PageLoading message="正在加载版本…" />
              ) : versions.isError ? (
                <PageError
                  message={
                    versions.error instanceof ApiError
                      ? versions.error.message
                      : '版本加载失败'
                  }
                  onRetry={() => void versions.refetch()}
                />
              ) : (
                <DataTable
                  columns={versionColumns}
                  data={versions.data ?? []}
                  emptyMessage="暂无版本"
                />
              )}
            </CardContent>
          </Card>
        </>
      )}

      <ConfirmDialog
        open={confirm !== null}
        title={
          confirm?.action === 'archive'
            ? '归档 Agent？'
            : confirm?.action === 'rollback'
              ? '回滚到该版本？'
              : '发布该版本？'
        }
        description={
          confirm?.action === 'archive'
            ? '归档后不能创建新版本或发布，但历史记录保留。'
            : '发布后新会话将使用该版本。'
        }
        confirmLabel={confirm?.action === 'archive' ? '归档' : '确认'}
        onCancel={() => setConfirm(null)}
        onConfirm={() => {
          const current = confirm;
          setConfirm(null);
          if (!current) {
            return;
          }
          const run =
            current.action === 'archive'
              ? updateAgent.mutateAsync({ status: 'archived' })
              : current.action === 'publish'
                ? publish.mutateAsync(current.versionId ?? '')
                : rollback.mutateAsync(current.versionId ?? '');
          void run.catch((error: unknown) => {
            setActionError(error instanceof ApiError ? error.message : '操作失败');
          });
        }}
      />
    </section>
  );
}

function AgentDraftForm({
  agent,
  canManage,
  onSave,
}: {
  agent: Agent;
  canManage: boolean;
  onSave: (values: DraftValues) => Promise<void>;
}) {
  const form = useForm<DraftValues>({
    resolver: zodResolver(draftSchema),
    defaultValues: toDefaults(agent.draftSnapshot),
  });
  const [formError, setFormError] = useState<string | null>(null);

  const submit = form.handleSubmit(async (values) => {
    setFormError(null);
    try {
      await onSave(values);
    } catch (error) {
      if (!applyServerFieldErrors(form.setError, error)) {
        setFormError(error instanceof ApiError ? error.message : '保存草稿失败');
      }
    }
  });

  return (
    <FormProvider {...form}>
      <form className="space-y-4" onSubmit={submit} noValidate>
        <fieldset disabled={!canManage} className="space-y-4">
        <div className="space-y-1.5">
          <label className="text-sm font-medium" htmlFor="instructions">
            Agent 指令
          </label>
          <Textarea id="instructions" {...form.register('instructions')} />
          {form.formState.errors.instructions && (
            <p className="text-xs text-destructive">
              {form.formState.errors.instructions.message}
            </p>
          )}
        </div>

        <div className="space-y-1.5">
          <label className="text-sm font-medium" htmlFor="sop">
            SOP（可选）
          </label>
          <Textarea id="sop" {...form.register('sop')} />
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <FormField<DraftValues> name="model.provider" label="模型供应商" />
          <FormField<DraftValues> name="model.name" label="模型名称" />
          <div className="space-y-1.5">
            <label className="text-sm font-medium" htmlFor="temperature">
              Temperature
            </label>
            <input
              id="temperature"
              type="number"
              step="0.1"
              min="0"
              max="2"
              className="h-9 w-full rounded-md border bg-background px-3 text-sm"
              {...form.register('model.temperature', { valueAsNumber: true })}
            />
          </div>
          <div className="space-y-1.5">
            <label className="text-sm font-medium" htmlFor="max_tokens">
              Max Tokens
            </label>
            <input
              id="max_tokens"
              type="number"
              min="1"
              className="h-9 w-full rounded-md border bg-background px-3 text-sm"
              {...form.register('model.max_tokens', { valueAsNumber: true })}
            />
          </div>
          <div className="space-y-1.5">
            <label className="text-sm font-medium" htmlFor="autonomy">
              自治等级
            </label>
            <select
              id="autonomy"
              className="h-9 w-full rounded-md border bg-background px-3 text-sm"
              {...form.register('autonomy')}
            >
              <option value="A0">A0 影子</option>
              <option value="A1">A1 人工确认</option>
              <option value="A2">A2 自动回复</option>
            </select>
          </div>
          <div className="space-y-1.5">
            <label className="text-sm font-medium" htmlFor="timeout_minutes">
              接管超时（分钟）
            </label>
            <input
              id="timeout_minutes"
              type="number"
              min="1"
              className="h-9 w-full rounded-md border bg-background px-3 text-sm"
              {...form.register('handoff_policy.timeout_minutes', {
                valueAsNumber: true,
              })}
            />
          </div>
        </div>

        <div className="space-y-1.5">
          <label className="text-sm font-medium" htmlFor="offline_message">
            离线留言提示（可选）
          </label>
          <Textarea id="offline_message" {...form.register('handoff_policy.offline_message')} />
        </div>
        </fieldset>

        {formError && (
          <p role="alert" className="text-sm text-destructive">
            {formError}
          </p>
        )}
        {canManage && (
          <Button type="submit" disabled={form.formState.isSubmitting}>
            {form.formState.isSubmitting ? '保存中…' : '保存草稿'}
          </Button>
        )}
      </form>
    </FormProvider>
  );
}
