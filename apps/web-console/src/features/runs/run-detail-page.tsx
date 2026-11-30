import { useState } from 'react';
import { Link, useParams } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { useSession } from '@/app/session';
import { ConfirmDialog } from '@/components/feedback/confirm-dialog';
import { PageError, PageLoading } from '@/components/feedback/page-state';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import type { AgentRunTrace } from '@/features/runs/runs-api';
import {
  useCancelRun,
  useRun,
  useRunTrace,
} from '@/features/runs/runs-hooks';

const CANCELLABLE = new Set(['queued', 'running']);

export function RunDetailPage() {
  const api = useApi();
  const session = useSession();
  const { runId = '' } = useParams();
  const run = useRun(api, runId);
  const trace = useRunTrace(api, runId);
  const cancelRun = useCancelRun(api, runId);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const canCancel =
    session.status === 'authenticated' && session.permissions.includes('run:cancel');

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <Link className="text-sm text-muted-foreground hover:underline" to="/runs">
          返回运行查询
        </Link>
        <h1 className="text-xl font-semibold tracking-tight">运行详情</h1>
      </header>

      {run.isPending ? (
        <PageLoading message="正在加载 Run…" />
      ) : run.isError ? (
        <PageError
          message={run.error instanceof ApiError ? run.error.message : 'Run 加载失败'}
          onRetry={() => void run.refetch()}
        />
      ) : (
        <>
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <CardTitle className="font-mono text-sm">{run.data.id}</CardTitle>
                <div className="flex items-center gap-2">
                  <Badge variant="outline">{run.data.state}</Badge>
                  {canCancel && CANCELLABLE.has(run.data.state) && (
                    <Button
                      variant="destructive"
                      size="sm"
                      onClick={() => setConfirmCancel(true)}
                    >
                      取消运行
                    </Button>
                  )}
                </div>
              </div>
            </CardHeader>
            <CardContent>
              <dl className="grid gap-2 text-sm sm:grid-cols-2">
                <Item label="Agent 版本" value={run.data.agentVersionId} />
                <Item label="模型" value={run.data.model ?? '—'} />
                <Item label="Trace ID" value={run.data.traceId || '—'} />
                <Item label="错误码" value={run.data.errorCode ?? '—'} />
                <Item label="输入 tokens" value={run.data.inputTokens ?? '—'} />
                <Item label="输出 tokens" value={run.data.outputTokens ?? '—'} />
              </dl>
            </CardContent>
          </Card>

          {actionError && <PageError message={actionError} />}

          {trace.isPending ? (
            <PageLoading message="正在加载 Trace…" />
          ) : trace.isError ? (
            <PageError
              message={
                trace.error instanceof ApiError ? trace.error.message : 'Trace 加载失败'
              }
              onRetry={() => void trace.refetch()}
            />
          ) : (
            <TraceView trace={trace.data} />
          )}
        </>
      )}

      <ConfirmDialog
        open={confirmCancel}
        title="取消运行？"
        description="将中止该 Run 的后续处理；已产生的副作用不会回滚。"
        confirmLabel="取消运行"
        onCancel={() => setConfirmCancel(false)}
        onConfirm={() => {
          setConfirmCancel(false);
          setActionError(null);
          void cancelRun.mutateAsync().catch((error: unknown) => {
            setActionError(error instanceof ApiError ? error.message : '取消失败');
          });
        }}
      />
    </section>
  );
}

function Item({ label, value }: { label: string; value: unknown }) {
  return (
    <div>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="font-mono">{String(value)}</dd>
    </div>
  );
}

function TraceView({ trace }: { trace: AgentRunTrace }) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <TraceSection title="Webhook" value={trace.webhook} />
      <TraceSection title="消息" value={trace.message} />
      <TraceSection title="处理记录" value={trace.processing} />
      <TraceSection title="会话" value={trace.conversation} />
      <TraceSection title="Run" value={trace.run} />
      <TraceSection title="模型调用" value={trace.modelCalls} />
      <TraceSection title="检索" value={trace.retrieval} />
      <TraceSection title="工具执行" value={trace.tools} />
      <TraceSection title="发送" value={trace.delivery} />
    </div>
  );
}

function TraceSection({ title, value }: { title: string; value: unknown }) {
  const empty =
    value == null || (Array.isArray(value) && value.length === 0);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
      </CardHeader>
      <CardContent className="text-sm">
        {empty ? (
          <p className="text-muted-foreground">无记录</p>
        ) : Array.isArray(value) ? (
          <div className="space-y-2">
            {value.map((item, index) => (
              <pre
                key={index}
                className="overflow-auto rounded-md border bg-muted/30 p-2 text-xs"
              >
                {JSON.stringify(item, null, 2)}
              </pre>
            ))}
          </div>
        ) : typeof value === 'object' ? (
          <dl className="grid gap-1.5">
            {Object.entries(value as Record<string, unknown>).map(([key, item]) => (
              <div key={key} className="flex gap-2">
                <dt className="shrink-0 text-muted-foreground">{key}</dt>
                <dd className="break-all font-mono text-xs">
                  {typeof item === 'object' && item !== null
                    ? JSON.stringify(item)
                    : String(item)}
                </dd>
              </div>
            ))}
          </dl>
        ) : (
          <p className="font-mono text-xs">{String(value)}</p>
        )}
      </CardContent>
    </Card>
  );
}
