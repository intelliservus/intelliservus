import type { components } from '@intelliservus/api-contracts';
import type { ApiClient } from '@/api/client';

export type Channel = components['schemas']['Channel'];
export type ChannelMapping = components['schemas']['ChannelMapping'];
export type ChannelWorkspace = components['schemas']['ChannelWorkspace'];
export type CreateChannelInput = components['schemas']['CreateChannelRequest'];
export type UpdateChannelInput = components['schemas']['UpdateChannelRequest'];

export function createChannelsApi(client: ApiClient) {
  return {
    list: (workspaceId: string) =>
      client.get<ChannelWorkspace>(`workspaces/${workspaceId}/channels`),
    create: (workspaceId: string, input: CreateChannelInput) =>
      client.post<ChannelWorkspace>(`workspaces/${workspaceId}/channels`, input),
    update: (channelId: string, input: UpdateChannelInput) =>
      client.patch<Channel>(`channels/${channelId}`, input),
  };
}
