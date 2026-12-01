import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import {
  DecisionBadge,
  ResourceStatusBadge,
  RiskBadge,
  RunStateBadge,
} from '@/components/status-badge';

describe('状态徽章', () => {
  it('Run 状态使用中文标签', () => {
    render(<RunStateBadge state="failed" />);
    expect(screen.getByText('失败')).toBeDefined();
  });

  it('未知 Run 状态原样显示', () => {
    render(<RunStateBadge state="mystery" />);
    expect(screen.getByText('mystery')).toBeDefined();
  });

  it('风险等级显示文字与级别', () => {
    render(<RiskBadge level="R3" />);
    expect(screen.getByText('R3 高风险')).toBeDefined();
  });

  it('审计决定使用语义文案', () => {
    render(
      <>
        <DecisionBadge decision="allow" />
        <DecisionBadge decision="deny" />
      </>,
    );
    expect(screen.getByText('允许')).toBeDefined();
    expect(screen.getByText('拒绝')).toBeDefined();
  });

  it('资源状态与未知状态', () => {
    render(
      <>
        <ResourceStatusBadge status="active" />
        <ResourceStatusBadge status="custom_state" />
      </>,
    );
    expect(screen.getByText('启用')).toBeDefined();
    expect(screen.getByText('custom_state')).toBeDefined();
  });
});
