import { Badge } from '@/components/ui/badge';
import { cn } from '@/lib/utils';

type Tone = 'neutral' | 'info' | 'success' | 'warning' | 'danger';

const TONE_CLASS: Record<Tone, string> = {
  neutral: 'border-border bg-muted text-foreground',
  info: 'border-info/30 bg-info/10 text-info',
  success: 'border-success/30 bg-success/10 text-success',
  warning: 'border-warning/30 bg-warning/10 text-warning',
  danger: 'border-destructive/30 bg-destructive/10 text-destructive',
};

export function StatusBadge({
  label,
  tone = 'neutral',
  title,
}: {
  label: string;
  tone?: Tone;
  title?: string;
}) {
  return (
    <Badge variant="outline" className={cn(TONE_CLASS[tone])} title={title}>
      {label}
    </Badge>
  );
}

const RUN_STATES: Record<string, { label: string; tone: Tone }> = {
  queued: { label: '排队', tone: 'neutral' },
  running: { label: '运行中', tone: 'info' },
  succeeded: { label: '成功', tone: 'success' },
  failed: { label: '失败', tone: 'danger' },
  cancelled: { label: '已取消', tone: 'neutral' },
  superseded: { label: '被替代', tone: 'neutral' },
};

export function RunStateBadge({ state }: { state: string }) {
  const entry = RUN_STATES[state];
  return <StatusBadge label={entry?.label ?? state} tone={entry?.tone ?? 'neutral'} />;
}

const RISKS: Record<string, { label: string; tone: Tone }> = {
  R0: { label: 'R0 低风险', tone: 'neutral' },
  R1: { label: 'R1 中低风险', tone: 'info' },
  R2: { label: 'R2 中高风险', tone: 'warning' },
  R3: { label: 'R3 高风险', tone: 'danger' },
};

export function RiskBadge({ level }: { level: string }) {
  const entry = RISKS[level];
  return <StatusBadge label={entry?.label ?? level} tone={entry?.tone ?? 'neutral'} />;
}

export function DecisionBadge({ decision }: { decision: string }) {
  if (decision === 'deny') {
    return <StatusBadge label="拒绝" tone="danger" />;
  }
  if (decision === 'allow') {
    return <StatusBadge label="允许" tone="success" />;
  }
  return <StatusBadge label={decision} />;
}

const RESOURCE_STATUS: Record<string, { label: string; tone: Tone }> = {
  active: { label: '启用', tone: 'success' },
  archived: { label: '已归档', tone: 'neutral' },
  disabled: { label: '停用', tone: 'neutral' },
  pending: { label: '待处理', tone: 'warning' },
  synced: { label: '已同步', tone: 'success' },
  failed: { label: '失败', tone: 'danger' },
  claimed: { label: '已认领', tone: 'info' },
  closed: { label: '已关闭', tone: 'neutral' },
  sent: { label: '已发送', tone: 'success' },
  rejected: { label: '已拒绝', tone: 'danger' },
  expired: { label: '已过期', tone: 'neutral' },
  sending: { label: '发送中', tone: 'info' },
  adopted_manually: { label: '人工采用', tone: 'info' },
  approved: { label: '已批准', tone: 'success' },
};

export function ResourceStatusBadge({ status }: { status: string }) {
  const entry = RESOURCE_STATUS[status];
  return <StatusBadge label={entry?.label ?? status} tone={entry?.tone ?? 'neutral'} />;
}
