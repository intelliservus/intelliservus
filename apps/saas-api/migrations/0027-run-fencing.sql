-- Up Migration
-- Run 租约与 fencing：拒绝过期 Worker 写入，保证单会话单 running。

ALTER TABLE agent.agent_runs
  ADD COLUMN fencing_token bigint NOT NULL DEFAULT 0,
  ADD COLUMN lease_until timestamptz,
  ADD COLUMN locked_by text;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM agent.agent_runs
     WHERE state = 'running'
     GROUP BY conversation_id HAVING count(*) > 1
  ) THEN
    RAISE EXCEPTION
      'multiple running runs exist; resolve them before applying 0027';
  END IF;
END
$$;

CREATE UNIQUE INDEX agent_runs_one_running
  ON agent.agent_runs (conversation_id) WHERE state = 'running';
CREATE INDEX agent_runs_lease_idx
  ON agent.agent_runs (lease_until) WHERE state = 'running';

-- Down Migration

DROP INDEX IF EXISTS agent.agent_runs_lease_idx;
DROP INDEX IF EXISTS agent.agent_runs_one_running;
ALTER TABLE agent.agent_runs
  DROP COLUMN IF EXISTS locked_by,
  DROP COLUMN IF EXISTS lease_until,
  DROP COLUMN IF EXISTS fencing_token;
