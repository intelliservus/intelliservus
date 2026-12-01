import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { FormProvider, useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useScope } from '@/app/scope';
import { useSession } from '@/app/session';
import { DataTable } from '@/components/data-table/data-table';
import { PageEmpty, PageError, PageLoading } from '@/components/feedback/page-state';
import { PageHeader } from '@/components/page-header';
import { FormField } from '@/components/form/form-field';
import { applyServerFieldErrors } from '@/components/form/server-errors';
import { ResourceStatusBadge } from '@/components/status-badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import type { Agent } from '@/features/agents/agents-api';
import { useAgents } from '@/features/agents/agents-hooks';
import type { Channel, ChannelMapping } from '@/features/channels/channels-api';
import {
  useChannels,
  useCreateChannel,
  useUpdateChannel,
} from '@/features/channels/channels-hooks';

const createSchema = z
  .object({
    mode: z.enum(['register', 'provision']),
    account_id: z.string().optional(),
    inbox_id: z.string().optional(),
    display_name: z.string().optional(),
    inbox_name: z.string().optional(),
  })
  .superRefine((value, ctx) => {
    if (value.mode === 'register') {
      if (!value.account_id?.trim()) {
        ctx.addIssue({ code: 'custom', path: ['account_id'], message: '请输入 Account ID' });
      }
      if (!value.inbox_id?.trim()) {
        ctx.addIssue({ code: 'custom', path: ['inbox_id'], message: '请输入 Inbox ID' });
      }
    }
    if (value.mode === 'provision' && !value.inbox_name?.trim()) {
      ctx.addIssue({ code: 'custom', path: ['inbox_name'], message: '请输入 Inbox 名称' });
    }
  });

type CreateChannelValues = z.infer<typeof createSchema>;

const editSchema = z.object({
  display_name: z.string().optional(),
  status: z.enum(['active', 'disabled']),
  default_agent_id: z.string().optional(),
});

type EditChannelValues = z.infer<typeof editSchema>;

export function ChannelsPage() {
  const scope = useScope();

  return (
    <section className="space-y-4">
      <PageHeader title="Chatwoot 接入" description="管理 Chatwoot 映射与工作空间渠道。" />

      {scope.status === 'invalid' && scope.error ? (
        <PageError message={scope.error} />
      ) : scope.workspaceId ? (
        <ChannelsPanel workspaceId={scope.workspaceId} />
      ) : (
        <PageEmpty
          title="尚未选择工作空间"
          description="在顶部选择工作空间后管理渠道。"
        />
      )}
    </section>
  );
}

function ChannelsPanel({ workspaceId }: { workspaceId: string }) {
  const api = useApi();
  const session = useSession();
  const channels = useChannels(api, workspaceId);
  const agents = useAgents(api, workspaceId);
  const [editing, setEditing] = useState<Channel | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const canManage =
    session.status === 'authenticated' && session.permissions.includes('channel:manage');

  const agentName = (agentId?: string | null) =>
    (agents.data ?? []).find((agent) => agent.id === agentId)?.name ?? '—';

  const columns: ColumnDef<Channel, unknown>[] = [
    {
      id: 'name',
      header: '渠道',
      cell: ({ row }) => row.original.displayName || row.original.inboxId,
    },
    { accessorKey: 'inboxId', header: 'Inbox ID' },
    {
      accessorKey: 'status',
      header: '状态',
      cell: ({ getValue }) => <ResourceStatusBadge status={String(getValue())} />,
    },
    {
      id: 'agent',
      header: '默认 Agent',
      cell: ({ row }) => agentName(row.original.defaultAgentId),
    },
    {
      id: 'actions',
      header: '操作',
      cell: ({ row }) =>
        canManage ? (
          <Button variant="outline" size="sm" onClick={() => setEditing(row.original)}>
            编辑
          </Button>
        ) : null,
    },
  ];

  return (
    <div className="space-y-4">
      {channels.isPending ? (
        <PageLoading message="正在加载渠道…" />
      ) : channels.isError ? (
        <PageError
          message={channels.error instanceof ApiError ? channels.error.message : '渠道加载失败'}
          onRetry={() => void channels.refetch()}
        />
      ) : (
        <>
          <MappingCard mapping={channels.data?.mapping ?? null} />
          {actionError && <PageError message={actionError} />}
          <DataTable
            columns={columns}
            data={channels.data?.channels ?? []}
            emptyMessage="暂无渠道"
            emptyAction={
              <Button variant="outline" size="sm" asChild>
                <a href="#channel-create">添加渠道</a>
              </Button>
            }
          />
        </>
      )}

      {canManage && (
        <Card id="channel-create">
          <CardHeader>
            <CardTitle>添加渠道</CardTitle>
            <CardDescription>登记已有 Chatwoot Channel，或自动开通新 Inbox。</CardDescription>
          </CardHeader>
          <CardContent>
            <CreateChannelForm
              workspaceId={workspaceId}
              onError={setActionError}
            />
          </CardContent>
        </Card>
      )}

      {canManage && editing && (
        <Card>
          <CardHeader>
            <CardTitle>编辑渠道</CardTitle>
            <CardDescription>{editing.displayName || editing.inboxId}</CardDescription>
          </CardHeader>
          <CardContent>
            <EditChannelForm
              channel={editing}
              agents={agents.data ?? []}
              onCancel={() => setEditing(null)}
              onSaved={() => setEditing(null)}
              onError={setActionError}
            />
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function MappingCard({ mapping }: { mapping: ChannelMapping | null }) {
  if (!mapping) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Chatwoot 映射</CardTitle>
          <CardDescription>尚未开通 Chatwoot Account 映射。</CardDescription>
        </CardHeader>
      </Card>
    );
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>Chatwoot 映射</CardTitle>
        <CardDescription>
          状态：{mapping.status} · 进度：{mapping.provisioningStep}
          {mapping.failedStep ? ` · 失败步骤：${mapping.failedStep}` : ''}
        </CardDescription>
      </CardHeader>
      {mapping.lastError && (
        <CardContent>
          <p role="alert" className="text-sm text-destructive">
            {mapping.lastError}
          </p>
        </CardContent>
      )}
    </Card>
  );
}

function CreateChannelForm({
  workspaceId,
  onError,
}: {
  workspaceId: string;
  onError: (message: string | null) => void;
}) {
  const api = useApi();
  const createChannel = useCreateChannel(api, workspaceId);
  const form = useForm<CreateChannelValues>({
    resolver: zodResolver(createSchema),
    defaultValues: { mode: 'register' },
  });
  const mode = useWatch({ control: form.control, name: 'mode' });
  const [formError, setFormError] = useState<string | null>(null);

  const submit = form.handleSubmit(async (values) => {
    setFormError(null);
    onError(null);
    const input =
      values.mode === 'register'
        ? {
            mode: 'register' as const,
            account_id: values.account_id?.trim(),
            inbox_id: values.inbox_id?.trim(),
            display_name: values.display_name?.trim() || undefined,
          }
        : {
            mode: 'provision' as const,
            inbox_name: values.inbox_name?.trim(),
            display_name: values.display_name?.trim() || undefined,
          };
    try {
      await createChannel.mutateAsync(input);
      form.reset({ mode: values.mode });
    } catch (error) {
      if (!applyServerFieldErrors(form.setError, error)) {
        setFormError(error instanceof ApiError ? error.message : '创建渠道失败');
      }
    }
  });

  return (
    <FormProvider {...form}>
      <form className="space-y-4" onSubmit={submit} noValidate>
        <div className="space-y-1.5">
          <label className="text-sm font-medium" htmlFor="channel-mode">
            方式
          </label>
          <select
            id="channel-mode"
            className="h-9 w-full max-w-sm rounded-md border bg-background px-3 text-sm"
            {...form.register('mode')}
          >
            <option value="register">登记已有 Channel</option>
            <option value="provision">自动开通新 Inbox</option>
          </select>
        </div>

        {mode === 'register' ? (
          <>
            <FormField<CreateChannelValues> name="account_id" label="Account ID" />
            <FormField<CreateChannelValues> name="inbox_id" label="Inbox ID" />
          </>
        ) : (
          <FormField<CreateChannelValues> name="inbox_name" label="Inbox 名称" />
        )}
        <FormField<CreateChannelValues> name="display_name" label="新渠道显示名称（可选）" />

        {formError && (
          <p role="alert" className="text-sm text-destructive">
            {formError}
          </p>
        )}
        <Button type="submit" disabled={form.formState.isSubmitting}>
          {form.formState.isSubmitting ? '提交中…' : '添加渠道'}
        </Button>
      </form>
    </FormProvider>
  );
}

function EditChannelForm({
  channel,
  agents,
  onCancel,
  onSaved,
  onError,
}: {
  channel: Channel;
  agents: Agent[];
  onCancel: () => void;
  onSaved: () => void;
  onError: (message: string | null) => void;
}) {
  const api = useApi();
  const updateChannel = useUpdateChannel(api);
  const form = useForm<EditChannelValues>({
    resolver: zodResolver(editSchema),
    defaultValues: {
      display_name: channel.displayName ?? '',
      status: channel.status,
      default_agent_id: channel.defaultAgentId ?? '',
    },
  });
  const [formError, setFormError] = useState<string | null>(null);
  const publishedAgents = agents.filter((agent) => agent.activeVersionId);

  const submit = form.handleSubmit(async (values) => {
    setFormError(null);
    onError(null);
    try {
      await updateChannel.mutateAsync({
        channelId: channel.id,
        input: {
          display_name: values.display_name?.trim() || undefined,
          status: values.status,
          default_agent_id: values.default_agent_id || null,
        },
      });
      onSaved();
    } catch (error) {
      if (!applyServerFieldErrors(form.setError, error)) {
        setFormError(error instanceof ApiError ? error.message : '保存渠道失败');
      }
    }
  });

  return (
    <FormProvider {...form}>
      <form className="space-y-4" onSubmit={submit} noValidate>
        <FormField<EditChannelValues> name="display_name" label="渠道显示名称" />
        <div className="space-y-1.5">
          <label className="text-sm font-medium" htmlFor="channel-status">
            状态
          </label>
          <select
            id="channel-status"
            className="h-9 w-full max-w-sm rounded-md border bg-background px-3 text-sm"
            {...form.register('status')}
          >
            <option value="active">启用</option>
            <option value="disabled">停用</option>
          </select>
        </div>
        <div className="space-y-1.5">
          <label className="text-sm font-medium" htmlFor="channel-agent">
            默认 Agent
          </label>
          <select
            id="channel-agent"
            className="h-9 w-full max-w-sm rounded-md border bg-background px-3 text-sm"
            {...form.register('default_agent_id')}
          >
            <option value="">不绑定</option>
            {publishedAgents.map((agent) => (
              <option key={agent.id} value={agent.id}>
                {agent.name}
              </option>
            ))}
          </select>
        </div>

        {formError && (
          <p role="alert" className="text-sm text-destructive">
            {formError}
          </p>
        )}
        <div className="flex gap-2">
          <Button type="submit" disabled={form.formState.isSubmitting}>
            {form.formState.isSubmitting ? '保存中…' : '保存'}
          </Button>
          <Button type="button" variant="outline" onClick={onCancel}>
            取消
          </Button>
        </div>
      </form>
    </FormProvider>
  );
}
