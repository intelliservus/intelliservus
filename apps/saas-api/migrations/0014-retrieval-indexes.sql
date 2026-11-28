-- Up Migration
-- 检索索引与 Run 的引用/检索摘要列。

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX knowledge_chunks_embedding_idx ON knowledge.chunks
  USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);

CREATE INDEX knowledge_chunks_trgm_idx ON knowledge.chunks
  USING gin (content gin_trgm_ops);

ALTER TABLE agent.agent_runs
  ADD COLUMN citations jsonb NOT NULL DEFAULT '[]'::jsonb,
  ADD COLUMN retrieval jsonb NOT NULL DEFAULT '{}'::jsonb;

-- Down Migration

ALTER TABLE agent.agent_runs DROP COLUMN IF EXISTS retrieval;
ALTER TABLE agent.agent_runs DROP COLUMN IF EXISTS citations;
DROP INDEX IF EXISTS knowledge.knowledge_chunks_trgm_idx;
DROP INDEX IF EXISTS knowledge.knowledge_chunks_embedding_idx;
-- 保留 pg_trgm 扩展：可能被其他索引使用。
