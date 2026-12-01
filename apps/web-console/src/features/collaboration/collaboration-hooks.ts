import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ApiClient } from '@/api/client';
import {
  createCollaborationApi,
  type HandoffSettingsInput,
  type OfflineStatus,
} from '@/features/collaboration/collaboration-api';

export const collaborationKeys = {
  handoffs: (workspaceId: string) => ['handoffs', workspaceId] as const,
  settings: (workspaceId: string) => ['handoff-settings', workspaceId] as const,
  offline: (workspaceId: string, status: OfflineStatus) =>
    ['offline-messages', workspaceId, status] as const,
  offlineAll: (workspaceId: string) => ['offline-messages', workspaceId] as const,
  drafts: (conversationId: string) => ['drafts', conversationId] as const,
  workspaceDrafts: (workspaceId: string, state?: string) =>
    ['workspace-drafts', workspaceId, state ?? 'all'] as const,
  approvals: (workspaceId: string) => ['tool-approvals', workspaceId] as const,
};

export function useHandoffs(client: ApiClient, workspaceId: string) {
  return useQuery({
    queryKey: collaborationKeys.handoffs(workspaceId),
    queryFn: () => createCollaborationApi(client).listHandoffs(workspaceId),
    enabled: Boolean(workspaceId),
  });
}

export function useCreateHandoff(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ conversationId, reason }: { conversationId: string; reason: string }) =>
      createCollaborationApi(client).createHandoff(conversationId, reason),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: collaborationKeys.handoffs(workspaceId) }),
  });
}

export function useHandoffSettings(client: ApiClient, workspaceId: string) {
  return useQuery({
    queryKey: collaborationKeys.settings(workspaceId),
    queryFn: () => createCollaborationApi(client).getSettings(workspaceId),
    enabled: Boolean(workspaceId),
  });
}

export function useSaveHandoffSettings(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: HandoffSettingsInput) =>
      createCollaborationApi(client).putSettings(workspaceId, input),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: collaborationKeys.settings(workspaceId) }),
  });
}

export function useOfflineMessages(
  client: ApiClient,
  workspaceId: string,
  status: OfflineStatus,
) {
  return useQuery({
    queryKey: collaborationKeys.offline(workspaceId, status),
    queryFn: () => createCollaborationApi(client).listOffline(workspaceId, status),
    enabled: Boolean(workspaceId),
  });
}

export function useClaimOffline(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (messageId: string) =>
      createCollaborationApi(client).claimOffline(messageId),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: collaborationKeys.offlineAll(workspaceId) }),
  });
}

export function useCloseOffline(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (messageId: string) =>
      createCollaborationApi(client).closeOffline(messageId),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: collaborationKeys.offlineAll(workspaceId) }),
  });
}

export function useConversationDrafts(client: ApiClient, conversationId: string) {
  return useQuery({
    queryKey: collaborationKeys.drafts(conversationId),
    queryFn: () => createCollaborationApi(client).listDrafts(conversationId),
    enabled: Boolean(conversationId),
  });
}

export function useWorkspaceDrafts(
  client: ApiClient,
  workspaceId: string,
  state = 'pending',
) {
  return useQuery({
    queryKey: collaborationKeys.workspaceDrafts(workspaceId, state),
    queryFn: () =>
      createCollaborationApi(client).listWorkspaceDrafts(workspaceId, {
        state,
        limit: 50,
      }),
    enabled: Boolean(workspaceId),
  });
}

export function useConfirmDraft(client: ApiClient, conversationId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ draftId, content }: { draftId: string; content?: string }) =>
      createCollaborationApi(client).confirmDraft(draftId, content),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: collaborationKeys.drafts(conversationId) });
      return queryClient.invalidateQueries({ queryKey: ['workspace-drafts'] });
    },
  });
}

export function useRejectDraft(client: ApiClient, conversationId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ draftId, reason }: { draftId: string; reason: string }) =>
      createCollaborationApi(client).rejectDraft(draftId, reason),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: collaborationKeys.drafts(conversationId) });
      return queryClient.invalidateQueries({ queryKey: ['workspace-drafts'] });
    },
  });
}

export function useToolApprovals(client: ApiClient, workspaceId: string) {
  return useQuery({
    queryKey: collaborationKeys.approvals(workspaceId),
    queryFn: () => createCollaborationApi(client).listApprovals(workspaceId),
    enabled: Boolean(workspaceId),
  });
}

export function useApproveExecution(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ executionId, note }: { executionId: string; note?: string }) =>
      createCollaborationApi(client).approveExecution(executionId, note),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: collaborationKeys.approvals(workspaceId) }),
  });
}

export function useRejectExecution(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ executionId, reason }: { executionId: string; reason: string }) =>
      createCollaborationApi(client).rejectExecution(executionId, reason),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: collaborationKeys.approvals(workspaceId) }),
  });
}
