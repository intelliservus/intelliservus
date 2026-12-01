import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type Handoff = components['schemas']['Handoff'];
export type HandoffSettings = components['schemas']['HandoffSettings'];
export type HandoffSettingsInput = components['schemas']['HandoffSettingsRequest'];
export type OfflineMessage = components['schemas']['OfflineMessage'];
export type ReplyDraft = components['schemas']['ReplyDraft'];
export type ReplyDraftPage = components['schemas']['ReplyDraftPage'];
export type ToolApproval = components['schemas']['ToolApproval'];
export type ToolApprovalResult = components['schemas']['ToolTestResult'];

export type OfflineStatus = 'pending' | 'claimed' | 'closed';

export function createCollaborationApi(client: ApiClient) {
  return {
    listHandoffs: (workspaceId: string) =>
      client.get<Handoff[]>(`workspaces/${workspaceId}/handoffs`),
    createHandoff: (conversationId: string, reason: string) =>
      client.post<Handoff>(`conversations/${conversationId}/handoff`, { reason }),
    getSettings: (workspaceId: string) =>
      client.get<HandoffSettings>(`workspaces/${workspaceId}/handoff-settings`),
    putSettings: (workspaceId: string, input: HandoffSettingsInput) =>
      client.put<HandoffSettings>(`workspaces/${workspaceId}/handoff-settings`, input),
    listOffline: (workspaceId: string, status: OfflineStatus) =>
      client.get<OfflineMessage[]>(
        `workspaces/${workspaceId}/offline-messages?status=${status}`,
      ),
    claimOffline: (messageId: string) =>
      client.post<void>(`offline-messages/${messageId}/claim`),
    closeOffline: (messageId: string) =>
      client.post<void>(`offline-messages/${messageId}/close`),
    listDrafts: (conversationId: string) =>
      client.get<ReplyDraft[]>(`conversations/${conversationId}/drafts`),
    listWorkspaceDrafts: (
      workspaceId: string,
      options: { state?: string; limit?: number; cursor?: string } = {},
    ) => {
      const params = new URLSearchParams();
      if (options.state) params.set('state', options.state);
      if (options.limit) params.set('limit', String(options.limit));
      if (options.cursor) params.set('cursor', options.cursor);
      const query = params.toString();
      return client.get<ReplyDraftPage>(
        `workspaces/${workspaceId}/reply-drafts${query ? `?${query}` : ''}`,
      );
    },
    confirmDraft: (draftId: string, content?: string) =>
      client.post<ReplyDraft>(`drafts/${draftId}/confirm`, { content: content ?? null }),
    rejectDraft: (draftId: string, reason: string) =>
      client.post<ReplyDraft>(`drafts/${draftId}/reject`, { reason }),
    listApprovals: (workspaceId: string) =>
      client.get<ToolApproval[]>(`workspaces/${workspaceId}/tool-approvals`),
    approveExecution: (executionId: string, note?: string) =>
      client.post<ToolApprovalResult>(`tools/executions/${executionId}/approve`, {
        note: note ?? null,
      }),
    rejectExecution: (executionId: string, reason: string) =>
      client.post(`tools/executions/${executionId}/reject`, { reason }),
  };
}
