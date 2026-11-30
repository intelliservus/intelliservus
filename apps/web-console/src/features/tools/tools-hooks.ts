import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ApiClient } from '@/api/client';
import {
  createToolsApi,
  type CreateToolCredentialInput,
  type CreateToolInput,
  type CreateToolVersionInput,
  type ToolTestInput,
} from '@/features/tools/tools-api';

export const toolKeys = {
  all: ['tools'] as const,
  list: (workspaceId: string) => ['tools', workspaceId] as const,
  credentials: (toolId: string) => ['tool-credentials', toolId] as const,
};

export function useTools(client: ApiClient, workspaceId: string) {
  return useQuery({
    queryKey: toolKeys.list(workspaceId),
    queryFn: () => createToolsApi(client).list(workspaceId),
    enabled: Boolean(workspaceId),
  });
}

export function useCreateTool(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateToolInput) =>
      createToolsApi(client).create(workspaceId, input),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: toolKeys.list(workspaceId) }),
  });
}

export function useCreateToolVersion(client: ApiClient, toolId: string) {
  return useMutation({
    mutationFn: (input: CreateToolVersionInput) =>
      createToolsApi(client).createVersion(toolId, input),
  });
}

export function useTestTool(client: ApiClient, toolId: string) {
  return useMutation({
    mutationFn: (input: ToolTestInput) => createToolsApi(client).test(toolId, input),
  });
}

export function useToolCredentials(client: ApiClient, toolId: string, enabled: boolean) {
  return useQuery({
    queryKey: toolKeys.credentials(toolId),
    queryFn: () => createToolsApi(client).listCredentials(toolId),
    enabled: enabled && Boolean(toolId),
  });
}

export function useCreateToolCredential(client: ApiClient, toolId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateToolCredentialInput) =>
      createToolsApi(client).createCredential(toolId, input),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: toolKeys.credentials(toolId) }),
  });
}

export function useRevokeToolCredential(client: ApiClient, toolId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (credentialId: string) =>
      createToolsApi(client).revokeCredential(toolId, credentialId),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: toolKeys.credentials(toolId) }),
  });
}
