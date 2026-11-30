import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type Workspace = components['schemas']['Workspace'];
export type CreateWorkspaceInput = components['schemas']['CreateWorkspaceRequest'];
export type UpdateWorkspaceInput = components['schemas']['UpdateWorkspaceRequest'];

function withTenant(path: string, tenantId?: string) {
  return tenantId ? `${path}?tenant_id=${encodeURIComponent(tenantId)}` : path;
}

export function createWorkspacesApi(client: ApiClient) {
  return {
    list: (tenantId?: string) => client.get<Workspace[]>(withTenant('workspaces', tenantId)),
    get: (id: string) => client.get<Workspace>(`workspaces/${id}`),
    create: (input: CreateWorkspaceInput, tenantId?: string) =>
      client.post<Workspace>(withTenant('workspaces', tenantId), input),
    update: (id: string, input: UpdateWorkspaceInput) =>
      client.patch<Workspace>(`workspaces/${id}`, input),
    remove: (id: string) => client.delete<void>(`workspaces/${id}`),
  };
}
