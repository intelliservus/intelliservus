import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ConfirmDialog } from '@/components/feedback/confirm-dialog';
import { PageEmpty, PageError, PageLoading } from '@/components/feedback/page-state';

describe('页面状态', () => {
  it('显示加载状态', () => {
    render(<PageLoading />);

    expect(screen.getByRole('status').textContent).toContain('正在加载');
  });

  it('显示空状态与描述', () => {
    render(<PageEmpty title="暂无租户" description="创建第一个租户开始使用" />);

    expect(screen.getByText('暂无租户')).toBeDefined();
    expect(screen.getByText('创建第一个租户开始使用')).toBeDefined();
  });

  it('显示错误并触发重试', async () => {
    const onRetry = vi.fn();
    render(<PageError message="加载失败" onRetry={onRetry} />);

    expect(screen.getByRole('alert').textContent).toContain('加载失败');
    await userEvent.click(screen.getByRole('button', { name: '重试' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});

describe('删除确认对话框', () => {
  it('关闭时不渲染', () => {
    render(
      <ConfirmDialog open={false} title="删除租户" onConfirm={vi.fn()} onCancel={vi.fn()} />,
    );

    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('取消时不执行确认回调', async () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(
      <ConfirmDialog
        open
        title="删除租户"
        description="删除后不可恢复"
        onConfirm={onConfirm}
        onCancel={onCancel}
      />,
    );

    expect(screen.getByRole('dialog').getAttribute('aria-modal')).toBe('true');
    await userEvent.click(screen.getByRole('button', { name: '取消' }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it('确认时执行确认回调', async () => {
    const onConfirm = vi.fn();
    render(
      <ConfirmDialog open title="删除租户" onConfirm={onConfirm} onCancel={vi.fn()} />,
    );

    await userEvent.click(screen.getByRole('button', { name: '确认' }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it('Escape 触发取消', () => {
    const onCancel = vi.fn();
    render(
      <ConfirmDialog open title="删除租户" onConfirm={vi.fn()} onCancel={onCancel} />,
    );

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onCancel).toHaveBeenCalledTimes(1);
  });
});
