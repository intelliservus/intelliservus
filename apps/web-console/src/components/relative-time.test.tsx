import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { RelativeTime } from '@/components/relative-time';

describe('RelativeTime', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-01T12:00:00Z'));
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it('显示中文相对时间并提供完整时间', () => {
    render(<RelativeTime value="2026-12-01T11:57:00Z" />);

    const time = screen.getByText('3分钟前');
    expect(time.getAttribute('datetime')).toBe('2026-12-01T11:57:00Z');
    expect(time.getAttribute('title')).toContain('2026');
  });

  it('空值显示占位符', () => {
    render(<RelativeTime value={null} />);
    expect(screen.getByText('—')).toBeDefined();
  });
});
