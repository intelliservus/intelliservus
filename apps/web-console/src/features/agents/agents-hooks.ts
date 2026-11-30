import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ApiClient } from '@/api/client';
import {
  createAgentsApi,
  type CreateAgentInput,
  type UpdateAgentInput,
} from '@/features/agents/agents-api';

export const agentKeys = {
  all: ['agents'] as const,
  list: (workspaceId: string) => ['agents', 'list', workspaceId] as const,
  detail: (agentId: string) => ['agents', 'detail', agentId] as const,
  versions: (agentId: string) => ['agents', 'versions', agentId] as const,
};

export function useAgents(client: ApiClient, workspaceId: string, enabled = true) {
  return useQuery({
    queryKey: agentKeys.list(workspaceId),
    queryFn: () => createAgentsApi(client).list(workspaceId),
    enabled: enabled && Boolean(workspaceId),
  });
}

export function useAgent(client: ApiClient, agentId: string) {
  return useQuery({
    queryKey: agentKeys.detail(agentId),
    queryFn: () => createAgentsApi(client).get(agentId),
    enabled: Boolean(agentId),
  });
}

export function useAgentVersions(client: ApiClient, agentId: string) {
  return useQuery({
    queryKey: agentKeys.versions(agentId),
    queryFn: () => createAgentsApi(client).listVersions(agentId),
    enabled: Boolean(agentId),
  });
}

export function useCreateAgent(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateAgentInput) =>
      createAgentsApi(client).create(workspaceId, input),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: agentKeys.list(workspaceId) }),
  });
}

export function useUpdateAgent(client: ApiClient, agentId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: UpdateAgentInput) =>
      createAgentsApi(client).update(agentId, input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: agentKeys.detail(agentId) });
      return queryClient.invalidateQueries({ queryKey: agentKeys.all });
    },
  });
}

export function useCreateAgentVersion(client: ApiClient, agentId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => createAgentsApi(client).createVersion(agentId),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: agentKeys.versions(agentId) }),
  });
}

export function usePublishAgent(client: ApiClient, agentId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (versionId: string) =>
      createAgentsApi(client).publish(agentId, versionId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: agentKeys.versions(agentId) });
      void queryClient.invalidateQueries({ queryKey: agentKeys.detail(agentId) });
      return queryClient.invalidateQueries({ queryKey: agentKeys.all });
    },
  });
}

export function useRollbackAgent(client: ApiClient, agentId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (versionId: string) =>
      createAgentsApi(client).rollback(agentId, versionId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: agentKeys.versions(agentId) });
      void queryClient.invalidateQueries({ queryKey: agentKeys.detail(agentId) });
      return queryClient.invalidateQueries({ queryKey: agentKeys.all });
    },
  });
}
