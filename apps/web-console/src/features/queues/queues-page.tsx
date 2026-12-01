import { useState, type ReactNode } from 'react';
import { Link, useLocation } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useScope } from '@/app/scope';
import { useSession } from '@/app/session';
import { PageEmpty, PageError, PageLoading } from '@/components/feedback/page-state';
import { PageHeader } from '@/components/page-header';
import { RelativeTime } from '@/components/relative-time';
import { Badge } from '@/components/ui/badge';
import { ResourceStatusBadge, RiskBadge } from '@/components/status-badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import type { ReplyDraft, ToolApproval } from '@/features/collaboration/collaboration-api';
import {
  useApproveExecution,
  useClaimOffline,
  useCloseOffline,
  useConfirmDraft,
  useHandoffs,
  useOfflineMessages,
  useRejectDraft,
  useRejectExecution,
  useToolApprovals,
  useWorkspaceDrafts,
} from '@/features/collaboration/collaboration-hooks';
import { useChannels } from '@/features/channels/channels-hooks';
import { chatwootConversationUrl } from '@/features/queues/chatwoot-link';
import { useWorkspaceRuns } from '@/features/runs/runs-hooks';

type QueueTab = 'handoffs' | 'drafts' | 'offline' | 'approvals' | 'runs';

function formatWhen(value?: string | null): string {
  return value ? new Date(value).toLocaleString('zh-CN') : '—';
}

const TABS: { id: QueueTab; label: string }[] = [
  { id: 'handoffs', label: '接管' },
  { id: 'drafts', label: 'A1 草稿' },
  { id: 'offline', label: '离线留言' },
  { id: 'approvals', label: '工具审批' },
  { id: 'runs', label: '失败 Run' },
];

export function QueuesPage() {
  const scope = useScope();

  return (
    <section className="space-y-4">
      <PageHeader
        title="待办中心"
        description="按当前工作空间集中处理接管、草稿、离线留言、工具审批与失败运行。"
      />
      {scope.status === 'invalid' && scope.error ? (
        <PageError message={scope.error} />
      ) : scope.workspaceId ? (
        <QueuesPanel workspaceId={scope.workspaceId} />
      ) : (
        <PageEmpty
          title="尚未选择工作空间"
          description="在顶部选择工作空间后查看待办。"
        />
      )}
    </section>
  );
}

function QueuesPanel({ workspaceId }: { workspaceId: string }) {
  const api = useApi();
  const session = useSession();
  const location = useLocation();
  const [tab, setTab] = useState<QueueTab>('handoffs');
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const channels = useChannels(api, workspaceId);
  const handoffs = useHandoffs(api, workspaceId);
  const drafts = useWorkspaceDrafts(api, workspaceId, 'pending');
  const offline = useOfflineMessages(api, workspaceId, 'pending');
  const approvals = useToolApprovals(api, workspaceId);
  const runs = useWorkspaceRuns(api, workspaceId, 50, 'failed');

  const permissions =
    session.status === 'authenticated' ? session.permissions : [];
  const canConfirm = permissions.includes('run:confirm');
  const canManageHandoff = permissions.includes('handoff:manage');
  const canApprove = permissions.includes('tool:approve');
  const accountId = channels.data?.mapping?.accountId ?? null;

  const pendingHandoffs = (handoffs.data ?? []).filter(
    (handoff) => handoff.status === 'pending',
  );
  const pendingDrafts = drafts.data?.items ?? [];
  const pendingOffline = offline.data ?? [];
  const pendingApprovals = (approvals.data ?? []).filter(
    (approval) => approval.state === 'pending',
  );
  const failedRuns = runs.data?.items ?? [];

  const counts: Record<QueueTab, number> = {
    handoffs: pendingHandoffs.length,
    drafts: pendingDrafts.length,
    offline: pendingOffline.length,
    approvals: pendingApprovals.length,
    runs: failedRuns.length,
  };

  const errors: Record<QueueTab, unknown> = {
    handoffs: handoffs.isError ? handoffs.error : null,
    drafts: drafts.isError ? drafts.error : null,
    offline: offline.isError ? offline.error : null,
    approvals: approvals.isError ? approvals.error : null,
    runs: runs.isError ? runs.error : null,
  };
  const loading: Record<QueueTab, boolean> = {
    handoffs: handoffs.isPending,
    drafts: drafts.isPending,
    offline: offline.isPending,
    approvals: approvals.isPending,
    runs: runs.isPending,
  };

  const ids: Record<QueueTab, string[]> = {
    handoffs: pendingHandoffs.map((item) => item.id),
    drafts: pendingDrafts.map((item) => item.id),
    offline: pendingOffline.map((item) => item.id),
    approvals: pendingApprovals.map((item) => item.id),
    runs: failedRuns.map((item) => item.id),
  };
  const activeId = selectedId && ids[tab].includes(selectedId) ? selectedId : ids[tab][0] ?? null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="待办分类">
        {TABS.map((item) => (
          <Button
            key={item.id}
            role="tab"
            aria-selected={tab === item.id}
            variant={tab === item.id ? 'default' : 'outline'}
            size="sm"
            onClick={() => {
              setTab(item.id);
              setSelectedId(null);
            }}
          >
            {item.label}
            <Badge variant={tab === item.id ? 'secondary' : 'outline'}>
              {counts[item.id]}
            </Badge>
          </Button>
        ))}
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Card>
          <CardContent className="p-2">
            {loading[tab] ? (
              <PageLoading message="正在加载待办…" />
            ) : errors[tab] ? (
              <PageError
                message={
                  errors[tab] instanceof ApiError
                    ? errors[tab].message
                    : '待办加载失败'
                }
              />
            ) : ids[tab].length === 0 ? (
              <div className="space-y-3 p-6 text-center text-sm text-muted-foreground">
                <p>当前没有待处理项。</p>
                <Button variant="outline" size="sm" asChild>
                  <Link to={{ pathname: '/runs', search: location.search }}>
                    查看运行
                  </Link>
                </Button>
              </div>
            ) : (
              <ul className="divide-y" role="list">
                {tab === 'handoffs' &&
                  pendingHandoffs.map((handoff) => (
                    <QueueRow
                      key={handoff.id}
                      active={activeId === handoff.id}
                      onClick={() => setSelectedId(handoff.id)}
                      title={handoff.reason || '接管请求'}
                      meta={`${handoff.conversationId.slice(0, 8)} · ${handoff.attempts ?? 0} 次尝试`}
                    />
                  ))}
                {tab === 'drafts' &&
                  pendingDrafts.map((draft) => (
                    <QueueRow
                      key={draft.id}
                      active={activeId === draft.id}
                      onClick={() => setSelectedId(draft.id)}
                      title={draft.content}
                      meta={<>{draft.sourceAutonomy} · <RelativeTime value={draft.createdAt} /></>}
                    />
                  ))}
                {tab === 'offline' &&
                  pendingOffline.map((message) => (
                    <QueueRow
                      key={message.id}
                      active={activeId === message.id}
                      onClick={() => setSelectedId(message.id)}
                      title={message.content}
                      meta={<RelativeTime value={message.createdAt} />}
                    />
                  ))}
                {tab === 'approvals' &&
                  pendingApprovals.map((approval) => (
                    <QueueRow
                      key={approval.id}
                      active={activeId === approval.id}
                      onClick={() => setSelectedId(approval.id)}
                      title={`风险 ${approval.riskLevel}`}
                      meta={<>请求于 <RelativeTime value={approval.requestedAt} /></>}
                    />
                  ))}
                {tab === 'runs' &&
                  failedRuns.map((run) => (
                    <QueueRow
                      key={run.id}
                      active={activeId === run.id}
                      onClick={() => setSelectedId(run.id)}
                      title={run.errorCode ?? run.id}
                      meta={<>{run.agentId.slice(0, 8)} · <RelativeTime value={run.createdAt} /></>}
                    />
                  ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4">
            {!activeId ? (
              <p className="py-10 text-center text-sm text-muted-foreground">
                选择左侧待办查看详情。
              </p>
            ) : tab === 'drafts' ? (
              <DraftDetail
                key={activeId}
                draft={pendingDrafts.find((item) => item.id === activeId)!}
                canConfirm={canConfirm}
                onDone={() => setSelectedId(null)}
              />
            ) : tab === 'handoffs' ? (
              <HandoffDetail
                handoff={pendingHandoffs.find((item) => item.id === activeId)!}
                accountId={accountId}
                manageHref={{
                  pathname: '/collaboration',
                  search: location.search,
                }}
              />
            ) : tab === 'offline' ? (
              <OfflineDetail
                message={pendingOffline.find((item) => item.id === activeId)!}
                workspaceId={workspaceId}
                canManage={canManageHandoff}
                onDone={() => setSelectedId(null)}
              />
            ) : tab === 'approvals' ? (
              <ApprovalDetail
                approval={pendingApprovals.find((item) => item.id === activeId)!}
                workspaceId={workspaceId}
                canApprove={canApprove}
                onDone={() => setSelectedId(null)}
              />
            ) : (
              <RunDetail
                runId={activeId}
                run={failedRuns.find((item) => item.id === activeId)!}
                search={location.search}
              />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function QueueRow({
  active,
  title,
  meta,
  onClick,
}: {
  active: boolean;
  title: string;
  meta: ReactNode;
  onClick: () => void;
}) {
  return (
    <li>
      <button
        type="button"
        className={`w-full space-y-1 rounded-md px-3 py-2 text-left ${
          active ? 'bg-accent' : 'hover:bg-accent/60'
        }`}
        onClick={onClick}
      >
        <span className="line-clamp-2 text-sm">{title}</span>
        <span className="block text-xs text-muted-foreground">{meta}</span>
      </button>
    </li>
  );
}

function DraftDetail({
  draft,
  canConfirm,
  onDone,
}: {
  draft: ReplyDraft;
  canConfirm: boolean;
  onDone: () => void;
}) {
  const api = useApi();
  const confirm = useConfirmDraft(api, draft.conversationId);
  const reject = useRejectDraft(api, draft.conversationId);
  const [content, setContent] = useState(draft.content);
  const [reason, setReason] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  return (
    <div className="space-y-4">
      <header className="space-y-1">
        <h2 className="text-base font-semibold">A1 草稿</h2>
        <p className="text-xs text-muted-foreground">
          会话 {draft.conversationId} · {draft.sourceAutonomy} · 到期{' '}
          {formatWhen(draft.expiresAt)}
        </p>
      </header>
      {error && <PageError message={error} />}
      {done && <p role="status" className="text-sm">{done}</p>}
      <textarea
        aria-label="草稿内容"
        className="min-h-32 w-full rounded-md border bg-background p-3 text-sm"
        value={content}
        disabled={!canConfirm}
        onChange={(event) => setContent(event.target.value)}
      />
      {canConfirm && (
        <div className="space-y-3">
          <Button
            disabled={!content.trim() || confirm.isPending}
            onClick={() => {
              setError(null);
              void confirm.mutateAsync({ draftId: draft.id, content }).then(
                () => {
                  setDone('草稿已发送');
                  onDone();
                },
                (err: unknown) =>
                  setError(err instanceof ApiError ? err.message : '确认草稿失败'),
              );
            }}
          >
            确认发送
          </Button>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              aria-label="拒绝原因"
              className="h-9 flex-1 rounded-md border bg-background px-3 text-sm"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="拒绝原因"
            />
            <Button
              variant="outline"
              disabled={!reason.trim() || reject.isPending}
              onClick={() => {
                setError(null);
                void reject.mutateAsync({ draftId: draft.id, reason }).then(
                  () => {
                    setDone('草稿已拒绝');
                    onDone();
                  },
                  (err: unknown) =>
                    setError(err instanceof ApiError ? err.message : '拒绝草稿失败'),
                );
              }}
            >
              拒绝
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function HandoffDetail({
  handoff,
  accountId,
  manageHref,
}: {
  handoff: {
    conversationId: string;
    reason: string;
    status: string;
    attempts?: number;
    lastError?: string | null;
  };
  accountId: string | null;
  manageHref: { pathname: string; search: string };
}) {
  const url = chatwootConversationUrl(accountId, handoff.conversationId);
  const [copied, setCopied] = useState(false);
  return (
    <div className="space-y-4">
      <header className="space-y-1">
        <h2 className="text-base font-semibold">接管请求</h2>
        <p className="text-sm text-muted-foreground">{handoff.reason || '无原因'}</p>
      </header>
      <dl className="grid gap-2 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-muted-foreground">状态</dt>
          <dd><ResourceStatusBadge status={handoff.status} /></dd>
        </div>
        <div>
          <dt className="text-muted-foreground">尝试次数</dt>
          <dd>{handoff.attempts ?? 0}</dd>
        </div>
        <div className="sm:col-span-2">
          <dt className="text-muted-foreground">会话</dt>
          <dd className="font-mono text-xs">{handoff.conversationId}</dd>
        </div>
        {handoff.lastError && (
          <div className="sm:col-span-2">
            <dt className="text-muted-foreground">最后错误</dt>
            <dd className="text-destructive">{handoff.lastError}</dd>
          </div>
        )}
      </dl>
      <div className="flex flex-wrap gap-2">
        {url ? (
          <Button asChild size="sm">
            <a href={url} target="_blank" rel="noreferrer">
              在 Chatwoot 打开
            </a>
          </Button>
        ) : (
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              void navigator.clipboard?.writeText(handoff.conversationId).then(
                () => setCopied(true),
                () => setCopied(false),
              );
            }}
          >
            {copied ? '已复制' : '复制会话 ID'}
          </Button>
        )}
        <Button variant="outline" size="sm" asChild>
          <Link to={manageHref}>前往协作页</Link>
        </Button>
      </div>
    </div>
  );
}

function OfflineDetail({
  message,
  workspaceId,
  canManage,
  onDone,
}: {
  message: { id: string; conversationId: string; content: string; createdAt?: string };
  workspaceId: string;
  canManage: boolean;
  onDone: () => void;
}) {
  const api = useApi();
  const claim = useClaimOffline(api, workspaceId);
  const close = useCloseOffline(api, workspaceId);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="space-y-4">
      <header className="space-y-1">
        <h2 className="text-base font-semibold">离线留言</h2>
        <p className="text-sm">{message.content}</p>
        <p className="text-xs text-muted-foreground">
          会话 {message.conversationId} · {formatWhen(message.createdAt)}
        </p>
      </header>
      {error && <PageError message={error} />}
      {canManage && (
        <div className="flex gap-2">
          <Button
            size="sm"
            disabled={claim.isPending}
            onClick={() => {
              setError(null);
              void claim.mutateAsync(message.id).then(onDone, (err: unknown) =>
                setError(err instanceof ApiError ? err.message : '认领失败'),
              );
            }}
          >
            认领
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={close.isPending}
            onClick={() => {
              setError(null);
              void close.mutateAsync(message.id).then(onDone, (err: unknown) =>
                setError(err instanceof ApiError ? err.message : '关闭失败'),
              );
            }}
          >
            关闭
          </Button>
        </div>
      )}
    </div>
  );
}

function ApprovalDetail({
  approval,
  workspaceId,
  canApprove,
  onDone,
}: {
  approval: ToolApproval;
  workspaceId: string;
  canApprove: boolean;
  onDone: () => void;
}) {
  const api = useApi();
  const approve = useApproveExecution(api, workspaceId);
  const reject = useRejectExecution(api, workspaceId);
  const [reason, setReason] = useState('');
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="space-y-4">
      <header className="space-y-1">
        <h2 className="text-base font-semibold">工具审批</h2>
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          执行 {approval.executionId}
          <RiskBadge level={approval.riskLevel} />
        </p>
        <p className="text-xs text-muted-foreground">
          请求于 {formatWhen(approval.requestedAt)}
        </p>
      </header>
      {error && <PageError message={error} />}
      {canApprove && (
        <div className="space-y-3">
          <Button
            size="sm"
            disabled={approve.isPending}
            onClick={() => {
              setError(null);
              void approve.mutateAsync({ executionId: approval.executionId }).then(
                onDone,
                (err: unknown) =>
                  setError(err instanceof ApiError ? err.message : '批准失败'),
              );
            }}
          >
            批准执行
          </Button>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              aria-label="拒绝原因"
              className="h-9 flex-1 rounded-md border bg-background px-3 text-sm"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="拒绝原因"
            />
            <Button
              variant="outline"
              disabled={!reason.trim() || reject.isPending}
              onClick={() => {
                setError(null);
                void reject
                  .mutateAsync({ executionId: approval.executionId, reason })
                  .then(onDone, (err: unknown) =>
                    setError(err instanceof ApiError ? err.message : '拒绝失败'),
                  );
              }}
            >
              拒绝
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function RunDetail({
  runId,
  run,
  search,
}: {
  runId: string;
  run: { id: string; errorCode?: string | null; agentId: string; createdAt?: string };
  search: string;
}) {
  return (
    <div className="space-y-4">
      <header className="space-y-1">
        <h2 className="text-base font-semibold">失败 Run</h2>
        <p className="text-sm text-muted-foreground">
          {run.errorCode ?? '未记录错误码'}
        </p>
        <p className="text-xs text-muted-foreground">
          Agent {run.agentId} · {formatWhen(run.createdAt)}
        </p>
      </header>
      <Button asChild size="sm">
        <Link to={{ pathname: `/runs/${runId}`, search }}>查看 Trace</Link>
      </Button>
    </div>
  );
}
