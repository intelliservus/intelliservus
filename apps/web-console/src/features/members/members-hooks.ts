import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ApiClient } from '@/api/client';
import {
  createMembersApi,
  type MemberRole,
} from '@/features/members/members-api';

export const memberKeys = {
  all: ['members'] as const,
  list: (workspaceId: string) => ['members', workspaceId] as const,
};

export function useMembers(client: ApiClient, workspaceId: string) {
  return useQuery({
    queryKey: memberKeys.list(workspaceId),
    queryFn: () => createMembersApi(client).list(workspaceId),
    enabled: Boolean(workspaceId),
  });
}

export function useUpdateMemberRole(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: MemberRole }) =>
      createMembersApi(client).updateRole(workspaceId, userId, { role }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: memberKeys.list(workspaceId) }),
  });
}

export function useRemoveMember(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) =>
      createMembersApi(client).remove(workspaceId, userId),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: memberKeys.list(workspaceId) }),
  });
}
