import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ApiClient } from '@/api/client';
import {
  createIdentityApi,
  type IdentityConfigInput,
} from '@/features/identity/identity-api';

export const identityKeys = {
  config: (workspaceId: string) => ['identity-config', workspaceId] as const,
  links: (workspaceId: string) => ['identity-links', workspaceId] as const,
};

export function useIdentityConfig(client: ApiClient, workspaceId: string) {
  return useQuery({
    queryKey: identityKeys.config(workspaceId),
    queryFn: () => createIdentityApi(client).getConfig(workspaceId),
    enabled: Boolean(workspaceId),
  });
}

export function useSaveIdentityConfig(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: IdentityConfigInput) =>
      createIdentityApi(client).putConfig(workspaceId, input),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: identityKeys.config(workspaceId) }),
  });
}

export function useIdentityLinks(client: ApiClient, workspaceId: string) {
  return useQuery({
    queryKey: identityKeys.links(workspaceId),
    queryFn: () => createIdentityApi(client).listLinks(workspaceId),
    enabled: Boolean(workspaceId),
  });
}

export function useRevokeIdentityLink(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (linkId: string) =>
      createIdentityApi(client).revokeLink(workspaceId, linkId),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: identityKeys.links(workspaceId) }),
  });
}
