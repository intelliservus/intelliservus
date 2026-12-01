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
import { Textarea } from '@/components/ui/textarea';
import type {
  Handoff,
  HandoffSettings,
  HandoffSettingsInput,
  OfflineMessage,
  OfflineStatus,
  ReplyDraft,
  ToolApproval,
} from '@/features/collaboration/collaboration-api';
import {
  useApproveExecution,
  useClaimOffline,
  useCloseOffline,
  useConfirmDraft,
  useConversationDrafts,
  useCreateHandoff,
  useHandoffSettings,
  useHandoffs,
  useOfflineMessages,
  useRejectDraft,
  useRejectExecution,
  useSaveHandoffSettings,
  useToolApprovals,
} from '@/features/collaboration/collaboration-hooks';
import { WorkspacePicker } from '@/features/workspaces/workspace-picker';

export function CollaborationPage() {
  const [workspaceId, setWorkspaceId] = useState('');

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">协作</h1>
        <p className="text-sm text-muted-foreground">
          处理接管、A1 草稿、离线留言与工具审批。
        </p>
      </header>

      <WorkspacePicker value={workspaceId} onChange={setWorkspaceId} />

      {workspaceId ? (
        <CollaborationPanel workspaceId={workspaceId} />
      ) : (
        <PageEmpty title="尚未选择工作空间" description="选择工作空间后处理人工协作。" />
      )}
    </section>
  );
}

function CollaborationPanel({ workspaceId }: { workspaceId: string }) {
  const session = useSession();
  const permissions =
    session.status === 'authenticated' ? session.permissions : [];

  return (
    <div className="space-y-4">
      <HandoffsSection workspaceId={workspaceId} />
      {permissions.includes('handoff:manage') && (
        <ManualHandoffSection workspaceId={workspaceId} />
      )}
      <DraftsSection canConfirm={permissions.includes('run:confirm')} />
      <SettingsSection
        workspaceId={workspaceId}
        canManage={permissions.includes('handoff:manage')}
      />
      <OfflineSection
        workspaceId={workspaceId}
        canManage={permissions.includes('handoff:manage')}
      />
      <ApprovalsSection
        workspaceId={workspaceId}
        canApprove={permissions.includes('tool:approve')}
      />
    </div>
  );
}

function HandoffsSection({ workspaceId }: { workspaceId: string }) {
  const api = useApi();
  const handoffs = useHandoffs(api, workspaceId);

  const columns: ColumnDef<Handoff, unknown>[] = [
    {
      accessorKey: 'conversationId',
      header: '会话',
      cell: ({ getValue }) => <span className="font-mono text-xs">{String(getValue())}</span>,
    },
    { accessorKey: 'reason', header: '原因' },
    {
      accessorKey: 'status',
      header: '状态',
      cell: ({ getValue }) => <Badge variant="outline">{String(getValue())}</Badge>,
    },
    {
      id: 'requestedBy',
      header: '请求方',
      cell: ({ row }) => row.original.requestedByType || '—',
    },
    {
      id: 'attempts',
      header: '尝试',
      cell: ({ row }) => row.original.attempts ?? 0,
    },
    {
      id: 'error',
      header: '最后错误',
      cell: ({ row }) => row.original.lastError || '—',
    },
  ];

  return (
    <Card>
      <CardHeader>
        <CardTitle>接管记录</CardTitle>
        <CardDescription>运行时的接管请求与同步状态。</CardDescription>
      </CardHeader>
      <CardContent>
        {handoffs.isPending ? (
          <PageLoading message="正在加载接管记录…" />
        ) : handoffs.isError ? (
          <PageError
            message={handoffs.error instanceof ApiError ? handoffs.error.message : '接管记录加载失败'}
            onRetry={() => void handoffs.refetch()}
          />
        ) : (
          <DataTable
            columns={columns}
            data={handoffs.data ?? []}
            emptyMessage="暂无接管记录"
          />
        )}
      </CardContent>
    </Card>
  );
}

function ManualHandoffSection({ workspaceId }: { workspaceId: string }) {
  const api = useApi();
  const createHandoff = useCreateHandoff(api, workspaceId);
  const [conversationId, setConversationId] = useState('');
  const [reason, setReason] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState(false);

  return (
    <Card>
      <CardHeader>
        <CardTitle>手动创建接管</CardTitle>
        <CardDescription>按会话 ID 触发接管；成功后接管记录会刷新。</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {created && (
          <p role="status" className="rounded-md border p-3 text-sm">
            接管已创建
          </p>
        )}
        {error && <PageError message={error} />}
        <form
          className="grid gap-3 md:grid-cols-[2fr_3fr_auto]"
          onSubmit={(event) => {
            event.preventDefault();
            setError(null);
            setCreated(false);
            void createHandoff
              .mutateAsync({
                conversationId: conversationId.trim(),
                reason: reason.trim(),
              })
              .then(
                () => {
                  setCreated(true);
                  setConversationId('');
                  setReason('');
                },
                (err: unknown) =>
                  setError(err instanceof ApiError ? err.message : '创建接管失败'),
              );
          }}
        >
          <label className="space-y-1 text-sm">
            <span className="font-medium">接管会话 ID</span>
            <input
              aria-label="接管会话 ID"
              className="h-9 w-full rounded-md border bg-background px-3 font-mono text-sm"
              value={conversationId}
              onChange={(event) => setConversationId(event.target.value)}
            />
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">原因</span>
            <input
              aria-label="接管原因"
              className="h-9 w-full rounded-md border bg-background px-3"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </label>
          <div className="flex items-end">
            <Button
              type="submit"
              disabled={!conversationId.trim() || createHandoff.isPending}
            >
              {createHandoff.isPending ? '创建中…' : '创建接管'}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

function DraftsSection({ canConfirm }: { canConfirm: boolean }) {
  const api = useApi();
  const [input, setInput] = useState('');
  const [conversationId, setConversationId] = useState('');
  const drafts = useConversationDrafts(api, conversationId);

  return (
    <Card>
      <CardHeader>
        <CardTitle>A1 草稿</CardTitle>
        <CardDescription>按会话 ID 查询；确认可修改内容后发送。</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <form
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            setConversationId(input.trim());
          }}
        >
          <input
            aria-label="会话 ID"
            className="h-9 flex-1 rounded-md border bg-background px-3 font-mono text-sm"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="00000000-0000-0000-0000-000000000000"
          />
          <Button type="submit" disabled={!input.trim()}>
            查询草稿
          </Button>
        </form>

        {!conversationId ? (
          <p className="text-sm text-muted-foreground">输入会话 ID 后查询草稿。</p>
        ) : drafts.isPending ? (
          <PageLoading message="正在加载草稿…" />
        ) : drafts.isError ? (
          <PageError
            message={drafts.error instanceof ApiError ? drafts.error.message : '草稿加载失败'}
            onRetry={() => void drafts.refetch()}
          />
        ) : drafts.data?.length === 0 ? (
          <PageEmpty title="暂无草稿" />
        ) : (
          drafts.data?.map((draft) => (
            <DraftCard
              key={`${draft.id}-${draft.state}`}
              draft={draft}
              conversationId={conversationId}
              canConfirm={canConfirm}
            />
          ))
        )}
      </CardContent>
    </Card>
  );
}

function DraftCard({
  draft,
  conversationId,
  canConfirm,
}: {
  draft: ReplyDraft;
  conversationId: string;
  canConfirm: boolean;
}) {
  const api = useApi();
  const confirmDraft = useConfirmDraft(api, conversationId);
  const rejectDraft = useRejectDraft(api, conversationId);
  const [content, setContent] = useState(draft.confirmedContent ?? draft.content);
  const [reason, setReason] = useState('');
  const [error, setError] = useState<string | null>(null);
  const pending = draft.state === 'pending';

  return (
    <div className="space-y-2 rounded-lg border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-mono text-xs">{draft.agentRunId}</span>
        <Badge variant="outline">{draft.state}</Badge>
      </div>
      <Textarea
        aria-label={`草稿内容 ${draft.id}`}
        value={content}
        disabled={!pending || !canConfirm}
        onChange={(event) => setContent(event.target.value)}
      />
      {pending && canConfirm && (
        <>
          <input
            aria-label={`拒绝原因 ${draft.id}`}
            className="h-9 w-full rounded-md border bg-background px-3 text-sm"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="拒绝原因（拒绝时必填）"
          />
          <div className="flex gap-2">
            <Button
              size="sm"
              disabled={!content.trim() || confirmDraft.isPending}
              onClick={() => {
                setError(null);
                void confirmDraft
                  .mutateAsync({
                    draftId: draft.id,
                    content: content.trim() === draft.content ? undefined : content.trim(),
                  })
                  .catch((err: unknown) =>
                    setError(err instanceof ApiError ? err.message : '确认发送失败'),
                  );
              }}
            >
              确认发送
            </Button>
            <Button
              size="sm"
              variant="destructive"
              disabled={!reason.trim() || rejectDraft.isPending}
              onClick={() => {
                setError(null);
                void rejectDraft
                  .mutateAsync({ draftId: draft.id, reason: reason.trim() })
                  .catch((err: unknown) =>
                    setError(err instanceof ApiError ? err.message : '拒绝失败'),
                  );
              }}
            >
              拒绝草稿
            </Button>
          </div>
        </>
      )}
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </div>
  );
}

function SettingsSection({
  workspaceId,
  canManage,
}: {
  workspaceId: string;
  canManage: boolean;
}) {
  const api = useApi();
  const settings = useHandoffSettings(api, workspaceId);
  const saveSettings = useSaveHandoffSettings(api, workspaceId);
  const [saved, setSaved] = useState(false);

  return (
    <Card>
      <CardHeader>
        <CardTitle>接管设置</CardTitle>
        <CardDescription>时区、离线开关、恢复策略与文案。</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {saved && (
          <p role="status" className="rounded-md border p-3 text-sm">
            接管设置已保存
          </p>
        )}
        {settings.isPending ? (
          <PageLoading message="正在加载接管设置…" />
        ) : settings.isError ? (
          <PageError
            message={settings.error instanceof ApiError ? settings.error.message : '接管设置加载失败'}
            onRetry={() => void settings.refetch()}
          />
        ) : (
          <SettingsForm
            key={JSON.stringify(settings.data)}
            settings={settings.data}
            canManage={canManage}
            onSave={async (input) => {
              setSaved(false);
              await saveSettings.mutateAsync(input);
              setSaved(true);
            }}
          />
        )}
      </CardContent>
    </Card>
  );
}

type Weekday = 'mon' | 'tue' | 'wed' | 'thu' | 'fri' | 'sat' | 'sun';
type Interval = { start: string; end: string };
type WeeklyHoursState = Record<Weekday, Interval[]>;

const WEEK_DAYS: Array<{ key: Weekday; label: string }> = [
  { key: 'mon', label: '周一' },
  { key: 'tue', label: '周二' },
  { key: 'wed', label: '周三' },
  { key: 'thu', label: '周四' },
  { key: 'fri', label: '周五' },
  { key: 'sat', label: '周六' },
  { key: 'sun', label: '周日' },
];

function toWeeklyHours(raw: HandoffSettings['weeklyHours']): WeeklyHoursState {
  const result = {} as WeeklyHoursState;
  for (const day of WEEK_DAYS) {
    const intervals = raw?.[day.key];
    result[day.key] = Array.isArray(intervals)
      ? intervals
          .filter((item) => Array.isArray(item) && item.length === 2)
          .map(([start, end]) => ({ start: String(start), end: String(end) }))
      : [];
  }
  return result;
}

function SettingsForm({
  settings,
  canManage,
  onSave,
}: {
  settings: HandoffSettings;
  canManage: boolean;
  onSave: (input: HandoffSettingsInput) => Promise<void>;
}) {
  const [form, setForm] = useState({
    timezone: settings.timezone,
    manualOffline: settings.manualOffline ?? false,
    recoveryStrategy: settings.recoveryStrategy,
    offlineMessage: settings.offlineMessage ?? '',
    expectedReply: settings.expectedReply ?? '',
  });
  const [weeklyHours, setWeeklyHours] = useState<WeeklyHoursState>(() =>
    toWeeklyHours(settings.weeklyHours),
  );
  const [holidays, setHolidays] = useState<string[]>(settings.holidays ?? []);
  const [holidayDraft, setHolidayDraft] = useState('');
  const [teamId, setTeamId] = useState(settings.chatwootTeamId ?? '');
  const [assigneeId, setAssigneeId] = useState(settings.chatwootAssigneeId ?? '');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  return (
    <form
      className="space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        setError(null);
        for (const day of WEEK_DAYS) {
          for (const interval of weeklyHours[day.key]) {
            if (!interval.start || !interval.end) {
              setError(`${day.label}的工作时间必须填写开始与结束`);
              return;
            }
            if (interval.start >= interval.end) {
              setError(`${day.label}的工作时间开始必须早于结束`);
              return;
            }
          }
        }
        const hasSchedule = WEEK_DAYS.some((day) => weeklyHours[day.key].length > 0);
        const weeklyPayload = hasSchedule
          ? Object.fromEntries(
              WEEK_DAYS.map((day) => [
                day.key,
                weeklyHours[day.key].map((interval) => [interval.start, interval.end]),
              ]),
            )
          : {};
        setSaving(true);
        void onSave({
          timezone: form.timezone.trim(),
          manual_offline: form.manualOffline,
          recovery_strategy: form.recoveryStrategy,
          offline_message: form.offlineMessage.trim() || null,
          expected_reply: form.expectedReply.trim() || null,
          weekly_hours: weeklyPayload,
          holidays,
          chatwoot_team_id: teamId.trim() || null,
          chatwoot_assignee_id: assigneeId.trim() || null,
        })
          .catch((err: unknown) => {
            setError(err instanceof ApiError ? err.message : '保存接管设置失败');
          })
          .finally(() => setSaving(false));
      }}
    >
      <div className="grid gap-3 md:grid-cols-2">
        <label className="space-y-1 text-sm">
          <span className="font-medium">时区</span>
          <input
            aria-label="时区"
            className="h-9 w-full rounded-md border bg-background px-3"
            value={form.timezone}
            disabled={!canManage}
            onChange={(event) => setForm({ ...form, timezone: event.target.value })}
          />
        </label>
        <label className="space-y-1 text-sm">
          <span className="font-medium">恢复策略</span>
          <select
            aria-label="恢复策略"
            className="h-9 w-full rounded-md border bg-background px-3"
            value={form.recoveryStrategy}
            disabled={!canManage}
            onChange={(event) =>
              setForm({
                ...form,
                recoveryStrategy: event.target.value as 'resume_ai' | 'stay_silent',
              })
            }
          >
            <option value="resume_ai">恢复 AI</option>
            <option value="stay_silent">保持静默</option>
          </select>
        </label>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={form.manualOffline}
          disabled={!canManage}
          onChange={(event) => setForm({ ...form, manualOffline: event.target.checked })}
        />
        手动置为离线
      </label>

      <section className="space-y-2">
        <h3 className="text-base font-semibold">工作时间</h3>
        <p className="text-xs text-muted-foreground">
          未设置任何时段时视为 7×24 在线；某天没有时段视为休息。
        </p>
        {WEEK_DAYS.map((day) => (
          <div key={day.key} className="space-y-2 rounded-md border p-2">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium">{day.label}</span>
              {canManage && (
                <Button
                  type="button"
                  size="xs"
                  variant="outline"
                  onClick={() =>
                    setWeeklyHours({
                      ...weeklyHours,
                      [day.key]: [
                        ...weeklyHours[day.key],
                        { start: '09:00', end: '18:00' },
                      ],
                    })
                  }
                >
                  添加时段
                </Button>
              )}
            </div>
            {weeklyHours[day.key].length === 0 ? (
              <p className="text-sm text-muted-foreground">休息 / 未设置</p>
            ) : (
              weeklyHours[day.key].map((interval, index) => (
                <div key={index} className="flex items-center gap-2">
                  <input
                    aria-label={`${day.label} 开始 ${index + 1}`}
                    type="time"
                    className="h-9 rounded-md border bg-background px-2 text-sm"
                    value={interval.start}
                    disabled={!canManage}
                    onChange={(event) => {
                      const next = weeklyHours[day.key].map((item, i) =>
                        i === index ? { ...item, start: event.target.value } : item,
                      );
                      setWeeklyHours({ ...weeklyHours, [day.key]: next });
                    }}
                  />
                  <span className="text-sm text-muted-foreground">–</span>
                  <input
                    aria-label={`${day.label} 结束 ${index + 1}`}
                    type="time"
                    className="h-9 rounded-md border bg-background px-2 text-sm"
                    value={interval.end}
                    disabled={!canManage}
                    onChange={(event) => {
                      const next = weeklyHours[day.key].map((item, i) =>
                        i === index ? { ...item, end: event.target.value } : item,
                      );
                      setWeeklyHours({ ...weeklyHours, [day.key]: next });
                    }}
                  />
                  {canManage && (
                    <Button
                      type="button"
                      size="xs"
                      variant="destructive"
                      onClick={() =>
                        setWeeklyHours({
                          ...weeklyHours,
                          [day.key]: weeklyHours[day.key].filter((_, i) => i !== index),
                        })
                      }
                    >
                      删除时段
                    </Button>
                  )}
                </div>
              ))
            )}
          </div>
        ))}
      </section>

      <section className="space-y-2">
        <h3 className="text-base font-semibold">节假日</h3>
        {canManage && (
          <div className="flex items-end gap-2">
            <label className="space-y-1 text-sm">
              <span className="font-medium">日期</span>
              <input
                aria-label="节假日日期"
                type="date"
                className="h-9 rounded-md border bg-background px-3"
                value={holidayDraft}
                onChange={(event) => setHolidayDraft(event.target.value)}
              />
            </label>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={!holidayDraft || holidays.includes(holidayDraft)}
              onClick={() => {
                setHolidays([...holidays, holidayDraft].sort());
                setHolidayDraft('');
              }}
            >
              添加节假日
            </Button>
          </div>
        )}
        {holidays.length === 0 ? (
          <p className="text-sm text-muted-foreground">未设置节假日。</p>
        ) : (
          <ul className="space-y-1">
            {holidays.map((date) => (
              <li
                key={date}
                className="flex items-center justify-between rounded-md border px-3 py-1.5 text-sm"
              >
                {date}
                {canManage && (
                  <Button
                    type="button"
                    size="xs"
                    variant="ghost"
                    aria-label={`删除节假日 ${date}`}
                    onClick={() => setHolidays(holidays.filter((item) => item !== date))}
                  >
                    删除
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="grid gap-3 md:grid-cols-2">
        <label className="space-y-1 text-sm">
          <span className="font-medium">Chatwoot Team ID</span>
          <input
            aria-label="Chatwoot Team ID"
            className="h-9 w-full rounded-md border bg-background px-3"
            value={teamId}
            disabled={!canManage}
            onChange={(event) => setTeamId(event.target.value)}
          />
        </label>
        <label className="space-y-1 text-sm">
          <span className="font-medium">Chatwoot Assignee ID</span>
          <input
            aria-label="Chatwoot Assignee ID"
            className="h-9 w-full rounded-md border bg-background px-3"
            value={assigneeId}
            disabled={!canManage}
            onChange={(event) => setAssigneeId(event.target.value)}
          />
        </label>
      </div>

      <label className="block space-y-1 text-sm">
        <span className="font-medium">离线留言提示</span>
        <Textarea
          aria-label="离线留言提示"
          value={form.offlineMessage}
          disabled={!canManage}
          onChange={(event) => setForm({ ...form, offlineMessage: event.target.value })}
        />
      </label>
      <label className="block space-y-1 text-sm">
        <span className="font-medium">期望回复</span>
        <Textarea
          aria-label="期望回复"
          value={form.expectedReply}
          disabled={!canManage}
          onChange={(event) => setForm({ ...form, expectedReply: event.target.value })}
        />
      </label>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {canManage && (
        <Button type="submit" disabled={saving}>
          {saving ? '保存中…' : '保存设置'}
        </Button>
      )}
    </form>
  );
}

const OFFLINE_STATUSES: OfflineStatus[] = ['pending', 'claimed', 'closed'];

function OfflineSection({
  workspaceId,
  canManage,
}: {
  workspaceId: string;
  canManage: boolean;
}) {
  const api = useApi();
  const [status, setStatus] = useState<OfflineStatus>('pending');
  const messages = useOfflineMessages(api, workspaceId, status);
  const claim = useClaimOffline(api, workspaceId);
  const close = useCloseOffline(api, workspaceId);
  const [error, setError] = useState<string | null>(null);

  const columns: ColumnDef<OfflineMessage, unknown>[] = [
    {
      accessorKey: 'conversationId',
      header: '会话',
      cell: ({ getValue }) => <span className="font-mono text-xs">{String(getValue())}</span>,
    },
    { accessorKey: 'content', header: '内容' },
    {
      accessorKey: 'status',
      header: '状态',
      cell: ({ getValue }) => <Badge variant="outline">{String(getValue())}</Badge>,
    },
    {
      accessorKey: 'createdAt',
      header: '创建时间',
      cell: ({ getValue }) =>
        getValue() ? new Date(String(getValue())).toLocaleString() : '—',
    },
    {
      id: 'actions',
      header: '操作',
      cell: ({ row }) =>
        canManage ? (
          <div className="flex gap-2">
            {row.original.status === 'pending' && (
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  setError(null);
                  void claim.mutateAsync(row.original.id).catch((err: unknown) =>
                    setError(err instanceof ApiError ? err.message : '认领失败'),
                  );
                }}
              >
                认领
              </Button>
            )}
            {row.original.status !== 'closed' && (
              <Button
                size="sm"
                variant="destructive"
                onClick={() => {
                  setError(null);
                  void close.mutateAsync(row.original.id).catch((err: unknown) =>
                    setError(err instanceof ApiError ? err.message : '关闭失败'),
                  );
                }}
              >
                关闭
              </Button>
            )}
          </div>
        ) : null,
    },
  ];

  return (
    <Card>
      <CardHeader>
        <CardTitle>离线留言</CardTitle>
        <CardDescription>按状态查看、认领与关闭离线留言。</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {error && <PageError message={error} />}
        <label className="space-y-1 text-sm">
          <span className="font-medium">状态</span>
          <select
            aria-label="留言状态"
            className="h-9 w-full max-w-xs rounded-md border bg-background px-3"
            value={status}
            onChange={(event) => setStatus(event.target.value as OfflineStatus)}
          >
            {OFFLINE_STATUSES.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>
        {messages.isPending ? (
          <PageLoading message="正在加载离线留言…" />
        ) : messages.isError ? (
          <PageError
            message={messages.error instanceof ApiError ? messages.error.message : '离线留言加载失败'}
            onRetry={() => void messages.refetch()}
          />
        ) : (
          <DataTable
            columns={columns}
            data={messages.data ?? []}
            emptyMessage="暂无离线留言"
          />
        )}
      </CardContent>
    </Card>
  );
}

function ApprovalsSection({
  workspaceId,
  canApprove,
}: {
  workspaceId: string;
  canApprove: boolean;
}) {
  const api = useApi();
  const approvals = useToolApprovals(api, workspaceId);
  const approve = useApproveExecution(api, workspaceId);
  const reject = useRejectExecution(api, workspaceId);
  const [error, setError] = useState<string | null>(null);

  const columns: ColumnDef<ToolApproval, unknown>[] = [
    {
      accessorKey: 'executionId',
      header: '执行',
      cell: ({ getValue }) => <span className="font-mono text-xs">{String(getValue())}</span>,
    },
    {
      accessorKey: 'riskLevel',
      header: '风险',
      cell: ({ getValue }) => <Badge variant="outline">{String(getValue())}</Badge>,
    },
    {
      accessorKey: 'state',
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
        canApprove && row.original.state === 'pending' ? (
          <ApprovalActions
            approval={row.original}
            onApprove={(note) => {
              setError(null);
              return approve
                .mutateAsync({ executionId: row.original.executionId, note })
                .then(() => undefined)
                .catch((err: unknown) => {
                  setError(err instanceof ApiError ? err.message : '批准失败');
                });
            }}
            onReject={(reason) => {
              setError(null);
              return reject
                .mutateAsync({ executionId: row.original.executionId, reason })
                .then(() => undefined)
                .catch((err: unknown) => {
                  setError(err instanceof ApiError ? err.message : '拒绝失败');
                });
            }}
          />
        ) : null,
    },
  ];

  return (
    <Card>
      <CardHeader>
        <CardTitle>工具审批</CardTitle>
        <CardDescription>待审批的 R2/R3 工具执行。</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {error && <PageError message={error} />}
        {approvals.isPending ? (
          <PageLoading message="正在加载工具审批…" />
        ) : approvals.isError ? (
          <PageError
            message={approvals.error instanceof ApiError ? approvals.error.message : '工具审批加载失败'}
            onRetry={() => void approvals.refetch()}
          />
        ) : (
          <DataTable
            columns={columns}
            data={approvals.data ?? []}
            emptyMessage="暂无待审批执行"
          />
        )}
      </CardContent>
    </Card>
  );
}

function ApprovalActions({
  approval,
  onApprove,
  onReject,
}: {
  approval: ToolApproval;
  onApprove: (note?: string) => Promise<void>;
  onReject: (reason: string) => Promise<void>;
}) {
  const [note, setNote] = useState('');
  const [confirm, setConfirm] = useState<'approve' | 'reject' | null>(null);

  return (
    <div className="space-y-2">
      <input
        aria-label={`审批备注 ${approval.executionId}`}
        className="h-8 w-full rounded-md border bg-background px-2 text-xs"
        value={note}
        onChange={(event) => setNote(event.target.value)}
        placeholder="备注 / 拒绝原因"
      />
      <div className="flex gap-2">
        <Button size="sm" variant="outline" onClick={() => setConfirm('approve')}>
          批准执行
        </Button>
        <Button
          size="sm"
          variant="destructive"
          disabled={!note.trim()}
          onClick={() => setConfirm('reject')}
        >
          拒绝执行
        </Button>
      </div>
      <ConfirmDialog
        open={confirm !== null}
        title={confirm === 'reject' ? '拒绝该执行？' : '批准并恢复执行？'}
        description={
          confirm === 'reject'
            ? '拒绝后该工具执行不会继续。'
            : '批准后将恢复执行，可能产生真实副作用。'
        }
        confirmLabel={confirm === 'reject' ? '拒绝' : '批准'}
        onCancel={() => setConfirm(null)}
        onConfirm={() => {
          const action = confirm;
          setConfirm(null);
          if (action === 'reject') {
            if (!note.trim()) {
              return;
            }
            void onReject(note.trim());
          } else {
            void onApprove(note.trim() || undefined);
          }
        }}
      />
    </div>
  );
}
