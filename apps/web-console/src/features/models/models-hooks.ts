import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ApiClient } from '@/api/client';
import {
  createModelsApi,
  type CreateModelConfigInput,
  type CreateModelProviderInput,
} from '@/features/models/models-api';

export const modelKeys = {
  providers: ['model-providers'] as const,
  configs: ['model-configs'] as const,
};

export function useModelProviders(client: ApiClient) {
  return useQuery({
    queryKey: modelKeys.providers,
    queryFn: () => createModelsApi(client).listProviders(),
  });
}

export function useCreateModelProvider(client: ApiClient) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateModelProviderInput) =>
      createModelsApi(client).createProvider(input),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: modelKeys.providers }),
  });
}

export function useModelConfigs(client: ApiClient) {
  return useQuery({
    queryKey: modelKeys.configs,
    queryFn: () => createModelsApi(client).listConfigs(),
  });
}

export function useCreateModelConfig(client: ApiClient) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateModelConfigInput) =>
      createModelsApi(client).createConfig(input),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: modelKeys.configs }),
  });
}
