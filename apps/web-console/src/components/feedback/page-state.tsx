import type { ReactNode } from 'react';
import { Button } from '@/components/ui/button';

export function PageLoading({ message = '正在加载…' }: { message?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-lg border border-dashed p-10 text-center text-sm text-muted-foreground"
    >
      {message}
    </div>
  );
}

export function PageEmpty({
  title = '暂无数据',
  description,
  action,
}: {
  title?: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="space-y-3 rounded-lg border border-dashed p-10 text-center">
      <p className="text-sm font-medium">{title}</p>
      {description && <p className="text-sm text-muted-foreground">{description}</p>}
      {action}
    </div>
  );
}

export function PageError({
  message = '加载失败，请稍后重试',
  onRetry,
}: {
  message?: string;
  onRetry?: () => void;
}) {
  return (
    <div role="alert" className="space-y-3 rounded-lg border border-destructive/40 p-6 text-sm">
      <p className="text-destructive">{message}</p>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry}>
          重试
        </Button>
      )}
    </div>
  );
}
