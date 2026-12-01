export function chatwootConversationUrl(
  accountId: string | null | undefined,
  conversationId: string | null | undefined,
): string | null {
  const base = (import.meta.env.VITE_CHATWOOT_BASE_URL ?? '').replace(/\/+$/, '');
  if (!base || !accountId || !conversationId) {
    return null;
  }
  return `${base}/app/accounts/${encodeURIComponent(accountId)}/conversations/${encodeURIComponent(conversationId)}`;
}
