import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type AgentRun = components['schemas']['AgentRun'];
export type AgentRunPage = components['schemas']['AgentRunPage'];
export type AgentRunTrace = components['schemas']['AgentRunTrace'];

export function createRunsApi(client: ApiClient) {
  return {
    list: (workspaceId: string, limit = 10, state?: string) => {
      const params = new URLSearchParams({ limit: String(limit) });
      if (state) params.set('state', state);
      return client.get<AgentRunPage>(
        `workspaces/${workspaceId}/agent-runs?${params.toString()}`,
      );
    },
    get: (runId: string) => client.get<AgentRun>(`agent-runs/${runId}`),
    trace: (runId: string) =>
      client.get<AgentRunTrace>(`agent-runs/${runId}/trace`),
    cancel: (runId: string) => client.post<void>(`agent-runs/${runId}/cancel`),
  };
}
