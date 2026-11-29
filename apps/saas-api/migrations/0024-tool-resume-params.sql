-- Up Migration
-- 待审批工具执行需要保留原始参数以恢复执行；参数用信封加密存储。

ALTER TABLE tooling.tool_executions ADD COLUMN params_ciphertext bytea;

-- Down Migration

ALTER TABLE tooling.tool_executions DROP COLUMN IF EXISTS params_ciphertext;
