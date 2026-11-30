import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type IdentityConfig = components['schemas']['IdentityConfig'];
export type IdentityConfigInput = components['schemas']['IdentityConfigRequest'];
export type IssuerConfig = components['schemas']['IssuerConfig'];
export type IdentityLink = components['schemas']['IdentityLink'];

export function createIdentityApi(client: ApiClient) {
  return {
    getConfig: (workspaceId: string) =>
      client.get<IdentityConfig>(`workspaces/${workspaceId}/identity-config`),
    putConfig: (workspaceId: string, input: IdentityConfigInput) =>
      client.put<IdentityConfig>(`workspaces/${workspaceId}/identity-config`, input),
    listLinks: (workspaceId: string) =>
      client.get<IdentityLink[]>(`workspaces/${workspaceId}/identity-links`),
    revokeLink: (workspaceId: string, linkId: string) =>
      client.delete<void>(`workspaces/${workspaceId}/identity-links/${linkId}`),
  };
}
