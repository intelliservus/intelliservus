import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type Member = components['schemas']['Member'];
export type UpdateMemberInput = components['schemas']['UpdateMemberRequest'];
export type MemberRole = UpdateMemberInput['role'];

export function createMembersApi(client: ApiClient) {
  return {
    list: (workspaceId: string) =>
      client.get<Member[]>(`workspaces/${workspaceId}/members`),
    updateRole: (workspaceId: string, userId: string, input: UpdateMemberInput) =>
      client.patch<Member>(`workspaces/${workspaceId}/members/${userId}`, input),
    remove: (workspaceId: string, userId: string) =>
      client.delete<void>(`workspaces/${workspaceId}/members/${userId}`),
  };
}
