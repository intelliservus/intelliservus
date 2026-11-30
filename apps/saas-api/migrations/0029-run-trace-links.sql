-- Up Migration
-- Run 全链路 Trace：发送段可定位到实际出站消息；入站段可按内部 message_id 回溯 outbox 事件。

ALTER TABLE agent.reply_drafts
  ADD COLUMN outbound_message_id uuid REFERENCES support.messages (id);

CREATE INDEX outbox_events_agent_run_message_idx
  ON integration.outbox_events ((payload->>'message_id'))
  WHERE event_type = 'agent.run.requested';

-- Down Migration

DROP INDEX IF EXISTS integration.outbox_events_agent_run_message_idx;
ALTER TABLE agent.reply_drafts DROP COLUMN IF EXISTS outbound_message_id;
