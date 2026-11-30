import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type Tenant = components['schemas']['Tenant'];
export type CreateTenantInput = components['schemas']['CreateTenantRequest'];
export type UpdateTenantInput = components['schemas']['UpdateTenantRequest'];

export function createTenantsApi(client: ApiClient) {
  return {
    list: () => client.get<Tenant[]>('tenants'),
    get: (id: string) => client.get<Tenant>(`tenants/${id}`),
    create: (input: CreateTenantInput) => client.post<Tenant>('tenants', input),
    update: (id: string, input: UpdateTenantInput) =>
      client.patch<Tenant>(`tenants/${id}`, input),
    remove: (id: string) => client.delete<void>(`tenants/${id}`),
  };
}
