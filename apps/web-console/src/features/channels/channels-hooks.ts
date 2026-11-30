import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ApiClient } from '@/api/client';
import {
  createChannelsApi,
  type CreateChannelInput,
  type UpdateChannelInput,
} from '@/features/channels/channels-api';

export const channelKeys = {
  all: ['channels'] as const,
  list: (workspaceId: string) => ['channels', workspaceId] as const,
};

export function useChannels(client: ApiClient, workspaceId: string, enabled = true) {
  return useQuery({
    queryKey: channelKeys.list(workspaceId),
    queryFn: () => createChannelsApi(client).list(workspaceId),
    enabled: enabled && Boolean(workspaceId),
  });
}

export function useCreateChannel(client: ApiClient, workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateChannelInput) =>
      createChannelsApi(client).create(workspaceId, input),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: channelKeys.list(workspaceId) }),
  });
}

export function useUpdateChannel(client: ApiClient) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ channelId, input }: { channelId: string; input: UpdateChannelInput }) =>
      createChannelsApi(client).update(channelId, input),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: channelKeys.all }),
  });
}
