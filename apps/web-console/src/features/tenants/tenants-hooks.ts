import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ApiClient } from '@/api/client';
import {
  createTenantsApi,
  type CreateTenantInput,
  type UpdateTenantInput,
} from '@/features/tenants/tenants-api';

export const tenantKeys = {
  all: ['tenants'] as const,
  detail: (id: string) => ['tenants', id] as const,
};

export function useTenants(
  client: ApiClient,
  options?: { enabled?: boolean },
) {
  return useQuery({
    queryKey: tenantKeys.all,
    queryFn: () => createTenantsApi(client).list(),
    enabled: options?.enabled ?? true,
  });
}

export function useTenant(client: ApiClient, id: string) {
  return useQuery({
    queryKey: tenantKeys.detail(id),
    queryFn: () => createTenantsApi(client).get(id),
  });
}

export function useCreateTenant(client: ApiClient) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateTenantInput) => createTenantsApi(client).create(input),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: tenantKeys.all }),
  });
}

export function useUpdateTenant(client: ApiClient) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: string; input: UpdateTenantInput }) =>
      createTenantsApi(client).update(id, input),
    onSuccess: (_tenant, variables) => {
      void queryClient.invalidateQueries({ queryKey: tenantKeys.all });
      return queryClient.invalidateQueries({ queryKey: tenantKeys.detail(variables.id) });
    },
  });
}

export function useDeleteTenant(client: ApiClient) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => createTenantsApi(client).remove(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: tenantKeys.all }),
  });
}
