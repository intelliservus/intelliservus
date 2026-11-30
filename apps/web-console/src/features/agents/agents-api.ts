import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type Agent = components['schemas']['Agent'];
export type AgentVersion = components['schemas']['AgentVersion'];
export type AgentRelease = components['schemas']['AgentRelease'];
export type AgentSnapshot = components['schemas']['AgentSnapshot'];
export type AgentModelConfig = components['schemas']['ModelConfig'];
export type AgentHandoffPolicy = components['schemas']['HandoffPolicy'];
export type CreateAgentInput = components['schemas']['CreateAgentRequest'];
export type UpdateAgentInput = components['schemas']['UpdateAgentRequest'];

export function createAgentsApi(client: ApiClient) {
  return {
    list: (workspaceId: string) =>
      client.get<Agent[]>(`workspaces/${workspaceId}/agents`),
    create: (workspaceId: string, input: CreateAgentInput) =>
      client.post<Agent>(`workspaces/${workspaceId}/agents`, input),
    get: (agentId: string) => client.get<Agent>(`agents/${agentId}`),
    update: (agentId: string, input: UpdateAgentInput) =>
      client.patch<Agent>(`agents/${agentId}`, input),
    listVersions: (agentId: string) =>
      client.get<AgentVersion[]>(`agents/${agentId}/versions`),
    createVersion: (agentId: string) =>
      client.post<AgentVersion>(`agents/${agentId}/versions`),
    publish: (agentId: string, versionId: string) =>
      client.post<AgentRelease>(`agents/${agentId}/publish`, { version_id: versionId }),
    rollback: (agentId: string, versionId: string) =>
      client.post<AgentRelease>(`agents/${agentId}/rollback`, { version_id: versionId }),
  };
}
