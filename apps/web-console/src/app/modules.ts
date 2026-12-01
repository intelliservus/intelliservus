import type { SessionState } from '@/app/session';

export type ModuleGroup = 'operations' | 'configuration' | 'governance' | 'platform';

export type AppModule = {
  path: string;
  title: string;
  description: string;
  permission: string;
  group: ModuleGroup;
  hidden?: boolean;
};

export const moduleGroups: readonly { id: ModuleGroup; label: string }[] = [
  { id: 'operations', label: '运营' },
  { id: 'configuration', label: '配置' },
  { id: 'governance', label: '治理' },
  { id: 'platform', label: '平台' },
];

export const appModules: readonly AppModule[] = [
  { path: 'overview', title: '工作台', description: '总览平台与企业客服运营情况', permission: 'overview:read', group: 'operations' },
  { path: 'queues', title: '待办中心', description: '接管、草稿、离线留言与工具审批', permission: 'handoff:read', group: 'operations' },
  { path: 'tenants', title: '租户', description: '租户信息与平台级资源管理', permission: 'tenant:read', group: 'platform' },
  { path: 'workspaces', title: '工作空间', description: '工作空间、成员与角色', permission: 'workspace:read', group: 'platform' },
  { path: 'channels', title: 'Chatwoot 接入', description: '渠道配置与 Chatwoot Account / Inbox 映射', permission: 'channel:read', group: 'configuration' },
  { path: 'agents', title: 'AI 智能体', description: '草稿、配置、版本、发布与回滚', permission: 'agent:read', group: 'configuration' },
  { path: 'identity', title: '身份', description: '企业 issuer、Widget 密钥与身份链接', permission: 'identity:read', group: 'governance' },
  { path: 'collaboration', title: 'AI 待办', description: '接管、A1 草稿、离线留言与工具审批', permission: 'handoff:read', group: 'operations' },
  { path: 'knowledge', title: '知识库', description: '文档摄取、版本与发布', permission: 'knowledge:read', group: 'configuration' },
  { path: 'tools', title: '工具', description: '工具定义、版本、凭证与执行记录', permission: 'tool:read', group: 'configuration' },
  { path: 'models', title: '模型', description: '模型供应商与模型配置', permission: 'model:read', group: 'configuration' },
  { path: 'evaluation', title: '评测', description: '测试集、回归运行与质检', permission: 'evaluation:read', group: 'governance', hidden: true },
  { path: 'analytics', title: '运营', description: '解决结果、用量与成本', permission: 'analytics:read', group: 'operations', hidden: true },
  { path: 'audit', title: '审计', description: '管理操作与安全拒绝记录', permission: 'audit:read', group: 'governance' },
  { path: 'runs', title: '运行', description: 'AgentRun 详情、Trace 与取消', permission: 'run:read', group: 'operations' },
];

export function resolveHomePath(session: SessionState): string {
  if (session.status !== 'authenticated') {
    return '/overview';
  }
  if (session.scope === 'platform') {
    return '/tenants';
  }
  const permissions = session.permissions;
  if (permissions.includes('agent:manage')) {
    return '/agents';
  }
  if (permissions.includes('handoff:manage')) {
    return '/queues';
  }
  if (permissions.includes('workspace:manage')) {
    return '/workspaces';
  }
  return '/overview';
}
