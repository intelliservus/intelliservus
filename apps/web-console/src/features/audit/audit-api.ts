import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type AuditLog = components['schemas']['AuditLog'];

export type AuditLogPage = {
  items: AuditLog[];
  next_cursor: string | null;
};

export type AuditFilters = {
  action?: string;
  decision?: 'allow' | 'deny' | '';
  resourceType?: string;
  actorId?: string;
  start?: string;
  end?: string;
};

export function createAuditApi(client: ApiClient) {
  return {
    list: ({
      cursor,
      limit,
      filters,
    }: {
      cursor: string | null;
      limit: number;
      filters: AuditFilters;
    }) => {
      const params = new URLSearchParams({ limit: String(limit) });
      if (cursor) {
        params.set('cursor', cursor);
      }
      if (filters.action?.trim()) {
        params.set('action', filters.action.trim());
      }
      if (filters.decision) {
        params.set('decision', filters.decision);
      }
      if (filters.resourceType?.trim()) {
        params.set('resourceType', filters.resourceType.trim());
      }
      if (filters.actorId?.trim()) {
        params.set('actorId', filters.actorId.trim());
      }
      if (filters.start) {
        params.set('start', filters.start);
      }
      if (filters.end) {
        params.set('end', filters.end);
      }
      return client.get<AuditLogPage>(`audit-logs?${params.toString()}`);
    },
  };
}
