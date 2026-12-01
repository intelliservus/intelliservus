import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type KnowledgeBase = components['schemas']['KnowledgeBase'];
export type KnowledgeDocument = components['schemas']['KnowledgeDocument'];
export type KnowledgeDocumentIngest = components['schemas']['KnowledgeDocumentIngest'];
export type DocumentVersion = components['schemas']['DocumentVersion'];
export type KnowledgeBaseVersion = components['schemas']['KnowledgeBaseVersion'];

export function createKnowledgeApi(client: ApiClient) {
  return {
    listBases: (workspaceId: string) =>
      client.get<KnowledgeBase[]>(`workspaces/${workspaceId}/knowledge-bases`),
    createBase: (workspaceId: string, name: string) =>
      client.post<KnowledgeBase>(`workspaces/${workspaceId}/knowledge-bases`, { name }),
    listDocuments: (kbId: string) =>
      client.get<KnowledgeDocument[]>(`kb/${kbId}/documents`),
    ingestFile: (kbId: string, file: File) => {
      const form = new FormData();
      form.append('file', file);
      return client.postForm<KnowledgeDocumentIngest>(`kb/${kbId}/documents`, form);
    },
    ingestUrl: (kbId: string, url: string, name?: string) => {
      const form = new FormData();
      form.append('url', url);
      if (name) {
        form.append('name', name);
      }
      return client.postForm<KnowledgeDocumentIngest>(`kb/${kbId}/documents`, form);
    },
    listVersions: (documentId: string) =>
      client.get<DocumentVersion[]>(`documents/${documentId}/versions`),
    listKbVersions: (kbId: string) =>
      client.get<KnowledgeBaseVersion[]>(`kb/${kbId}/versions`),
    publish: (kbId: string) =>
      client.post<KnowledgeBaseVersion>(`kb/${kbId}/publish`, {}),
  };
}
