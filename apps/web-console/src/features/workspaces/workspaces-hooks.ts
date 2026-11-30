import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ApiClient } from '@/api/client';
import {
  createWorkspacesApi,
  type CreateWorkspaceInput,
  type UpdateWorkspaceInput,
} from '@/features/workspaces/workspaces-api';

export const workspaceKeys = {
  all: ['workspaces'] as const,
  list: (tenantId?: string) => ['workspaces', tenantId ?? 'self'] as const,
  detail: (id: string) => ['workspaces', 'detail', id] as const,
};

export function useWorkspaces(
  client: ApiClient,
  tenantId?: string,
  options?: { enabled?: boolean },
) {
  return useQuery({
    queryKey: workspaceKeys.list(tenantId),
    queryFn: () => createWorkspacesApi(client).list(tenantId),
    enabled: options?.enabled ?? true,
  });
}

export function useWorkspace(client: ApiClient, id: string) {
  return useQuery({
    queryKey: workspaceKeys.detail(id),
    queryFn: () => createWorkspacesApi(client).get(id),
  });
}

export function useCreateWorkspace(client: ApiClient) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ input, tenantId }: { input: CreateWorkspaceInput; tenantId?: string }) =>
      createWorkspacesApi(client).create(input, tenantId),
    onSuccess: (_workspace, variables) => {
      void queryClient.invalidateQueries({ queryKey: workspaceKeys.all });
      return queryClient.invalidateQueries({
        queryKey: workspaceKeys.list(variables.tenantId),
      });
    },
  });
}

export function useUpdateWorkspace(client: ApiClient) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: string; input: UpdateWorkspaceInput }) =>
      createWorkspacesApi(client).update(id, input),
    onSuccess: (_workspace, variables) => {
      void queryClient.invalidateQueries({ queryKey: workspaceKeys.all });
      return queryClient.invalidateQueries({
        queryKey: workspaceKeys.detail(variables.id),
      });
    },
  });
}

export function useDeleteWorkspace(client: ApiClient) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => createWorkspacesApi(client).remove(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: workspaceKeys.all }),
  });
}
