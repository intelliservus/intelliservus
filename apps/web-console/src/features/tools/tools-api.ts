import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type Tool = components['schemas']['Tool'];
export type ToolVersion = components['schemas']['ToolVersion'];
export type ToolCredential = components['schemas']['ToolCredential'];
export type ToolTestResult = components['schemas']['ToolTestResult'];
export type CreateToolInput = components['schemas']['CreateToolRequest'];
export type CreateToolVersionInput = components['schemas']['CreateToolVersionRequest'];
export type CreateToolCredentialInput = components['schemas']['CreateToolCredentialRequest'];
export type ToolTestInput = components['schemas']['ToolTestRequest'];

export function createToolsApi(client: ApiClient) {
  return {
    list: (workspaceId: string) => client.get<Tool[]>(`workspaces/${workspaceId}/tools`),
    create: (workspaceId: string, input: CreateToolInput) =>
      client.post<Tool>(`workspaces/${workspaceId}/tools`, input),
    createVersion: (toolId: string, input: CreateToolVersionInput) =>
      client.post<ToolVersion>(`tools/${toolId}/versions`, input),
    listVersions: (toolId: string) =>
      client.get<ToolVersion[]>(`tools/${toolId}/versions`),
    test: (toolId: string, input: ToolTestInput) =>
      client.post<ToolTestResult>(`tools/${toolId}/test`, input),
    listCredentials: (toolId: string) =>
      client.get<ToolCredential[]>(`tools/${toolId}/credentials`),
    createCredential: (toolId: string, input: CreateToolCredentialInput) =>
      client.post<ToolCredential>(`tools/${toolId}/credentials`, input),
    revokeCredential: (toolId: string, credentialId: string) =>
      client.delete<void>(`tools/${toolId}/credentials/${credentialId}`),
  };
}
