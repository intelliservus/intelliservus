import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type AgentRun = components['schemas']['AgentRun'];
export type AgentRunPage = components['schemas']['AgentRunPage'];
export type AgentRunTrace = components['schemas']['AgentRunTrace'];

export function createRunsApi(client: ApiClient) {
  return {
    list: (
      workspaceId: string,
      options: { limit?: number; state?: string; cursor?: string | null } = {},
    ) => {
      const params = new URLSearchParams({
        limit: String(options.limit ?? 10),
      });
      if (options.state) params.set('state', options.state);
      if (options.cursor) params.set('cursor', options.cursor);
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
