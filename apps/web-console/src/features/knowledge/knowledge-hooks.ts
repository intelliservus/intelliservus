import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ApiClient } from '@/api/client';
import { createKnowledgeApi } from '@/features/knowledge/knowledge-api';

export const knowledgeKeys = {
  all: ['knowledge-bases'] as const,
  bases: (workspaceId: string) => ['knowledge-bases', workspaceId] as const,
  documents: (kbId: string) => ['knowledge-documents', kbId] as const,
  versions: (documentId: string) => ['document-versions', documentId] as const,
  kbVersions: (kbId: string) => ['knowledge-base-versions', kbId] as const,
};

export function useKnowledgeBases(client: ApiClient, workspaceId: string) {
  return useQuery({
    queryKey: knowledgeKeys.bases(workspaceId),
    queryFn: () => createKnowledgeApi(client).listBases(workspaceId),
    enabled: Boolean(workspaceId),
  });
}

export function useCreateKnowledgeBase(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => createKnowledgeApi(client).createBase(workspaceId, name),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: knowledgeKeys.bases(workspaceId) }),
  });
}

export function useKnowledgeDocuments(client: ApiClient, kbId: string) {
  return useQuery({
    queryKey: knowledgeKeys.documents(kbId),
    queryFn: () => createKnowledgeApi(client).listDocuments(kbId),
    enabled: Boolean(kbId),
  });
}

export function useIngestFile(client: ApiClient, kbId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => createKnowledgeApi(client).ingestFile(kbId, file),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: knowledgeKeys.documents(kbId) }),
  });
}

export function useIngestUrl(client: ApiClient, kbId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ url, name }: { url: string; name?: string }) =>
      createKnowledgeApi(client).ingestUrl(kbId, url, name),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: knowledgeKeys.documents(kbId) }),
  });
}

export function useDocumentVersions(client: ApiClient, documentId: string, enabled: boolean) {
  return useQuery({
    queryKey: knowledgeKeys.versions(documentId),
    queryFn: () => createKnowledgeApi(client).listVersions(documentId),
    enabled: enabled && Boolean(documentId),
  });
}

export function useKnowledgeBaseVersions(
  client: ApiClient,
  kbId: string,
  enabled: boolean,
) {
  return useQuery({
    queryKey: knowledgeKeys.kbVersions(kbId),
    queryFn: () => createKnowledgeApi(client).listKbVersions(kbId),
    enabled: enabled && Boolean(kbId),
  });
}

export function usePublishKnowledgeBase(client: ApiClient, kbId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => createKnowledgeApi(client).publish(kbId),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: knowledgeKeys.documents(kbId) }),
  });
}
