import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ApiClient } from '@/api/client';
import { createRunsApi } from '@/features/runs/runs-api';

export const runKeys = {
  all: ['agent-runs'] as const,
  list: (workspaceId: string, state?: string) =>
    ['agent-runs', 'list', workspaceId, state ?? 'all'] as const,
  detail: (runId: string) => ['agent-runs', runId] as const,
  trace: (runId: string) => ['agent-runs', runId, 'trace'] as const,
};

export function useWorkspaceRuns(
  client: ApiClient,
  workspaceId: string,
  limit = 10,
  state?: string,
) {
  return useQuery({
    queryKey: runKeys.list(workspaceId, state),
    queryFn: () => createRunsApi(client).list(workspaceId, limit, state),
    enabled: Boolean(workspaceId),
  });
}

export function useRun(client: ApiClient, runId: string) {
  return useQuery({
    queryKey: runKeys.detail(runId),
    queryFn: () => createRunsApi(client).get(runId),
    enabled: Boolean(runId),
  });
}

export function useRunTrace(client: ApiClient, runId: string) {
  return useQuery({
    queryKey: runKeys.trace(runId),
    queryFn: () => createRunsApi(client).trace(runId),
    enabled: Boolean(runId),
  });
}

export function useCancelRun(client: ApiClient, runId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => createRunsApi(client).cancel(runId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: runKeys.detail(runId) });
      return queryClient.invalidateQueries({ queryKey: runKeys.trace(runId) });
    },
  });
}
