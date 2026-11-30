import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type ModelProvider = components['schemas']['ModelProvider'];
export type ModelConfigEntry = components['schemas']['ModelConfigEntry'];
export type CreateModelProviderInput = components['schemas']['CreateModelProviderRequest'];
export type CreateModelConfigInput = components['schemas']['CreateModelConfigRequest'];

export function createModelsApi(client: ApiClient) {
  return {
    listProviders: () => client.get<ModelProvider[]>('model-providers'),
    createProvider: (input: CreateModelProviderInput) =>
      client.post<ModelProvider>('model-providers', input),
    listConfigs: () => client.get<ModelConfigEntry[]>('model-configs'),
    createConfig: (input: CreateModelConfigInput) =>
      client.post<ModelConfigEntry>('model-configs', input),
  };
}
