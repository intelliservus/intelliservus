const relative = new Intl.RelativeTimeFormat('zh-CN', { numeric: 'auto' });

function relativeLabel(value: string): string {
  const date = new Date(value);
  const diffSeconds = (date.getTime() - Date.now()) / 1000;
  const abs = Math.abs(diffSeconds);
  if (abs < 60) {
    return relative.format(Math.round(diffSeconds), 'second');
  }
  if (abs < 3600) {
    return relative.format(Math.round(diffSeconds / 60), 'minute');
  }
  if (abs < 86400) {
    return relative.format(Math.round(diffSeconds / 3600), 'hour');
  }
  if (abs < 86400 * 30) {
    return relative.format(Math.round(diffSeconds / 86400), 'day');
  }
  if (abs < 86400 * 365) {
    return relative.format(Math.round(diffSeconds / (86400 * 30)), 'month');
  }
  return relative.format(Math.round(diffSeconds / (86400 * 365)), 'year');
}

export function RelativeTime({
  value,
  className,
}: {
  value?: string | null;
  className?: string;
}) {
  if (!value) {
    return <span className={className}>—</span>;
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return <span className={className}>—</span>;
  }
  return (
    <time
      dateTime={value}
      title={date.toLocaleString('zh-CN', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        timeZoneName: 'short',
      })}
      className={className}
    >
      {relativeLabel(value)}
    </time>
  );
}
