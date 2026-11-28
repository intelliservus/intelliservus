-- Up Migration
-- 知识库：知识库、文档、不可变文档版本、chunk（向量 + 关键词）、发布快照与摄取任务。

CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA IF NOT EXISTS knowledge;

CREATE TABLE knowledge.knowledge_bases (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id    uuid NOT NULL,
  workspace_id uuid NOT NULL,
  name         text NOT NULL,
  status       text NOT NULL DEFAULT 'active'
               CHECK (status IN ('active', 'archived')),
  created_by   uuid,
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (workspace_id, name)
);
CREATE INDEX knowledge_bases_workspace_idx ON knowledge.knowledge_bases (workspace_id);

CREATE TABLE knowledge.documents (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id         uuid NOT NULL,
  workspace_id      uuid NOT NULL,
  knowledge_base_id uuid NOT NULL
                    REFERENCES knowledge.knowledge_bases (id) ON DELETE CASCADE,
  name              text NOT NULL,
  source_type       text NOT NULL CHECK (source_type IN ('file', 'url')),
  source_uri        text,
  status            text NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'archived')),
  created_by        uuid,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX documents_kb_idx ON knowledge.documents (knowledge_base_id, created_at DESC);

CREATE TABLE knowledge.document_versions (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id       uuid NOT NULL REFERENCES knowledge.documents (id) ON DELETE CASCADE,
  tenant_id         uuid NOT NULL,
  workspace_id      uuid NOT NULL,
  knowledge_base_id uuid NOT NULL,
  version_no        integer NOT NULL,
  checksum          text NOT NULL,
  storage_key       text NOT NULL,
  source_uri        text,
  parser            text,
  status            text NOT NULL DEFAULT 'draft'
                    CHECK (status IN ('draft', 'ready', 'failed')),
  created_by        uuid,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  UNIQUE (document_id, version_no)
);

CREATE TABLE knowledge.chunks (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL,
  workspace_id        uuid NOT NULL,
  knowledge_base_id   uuid NOT NULL,
  document_version_id uuid NOT NULL
                      REFERENCES knowledge.document_versions (id) ON DELETE CASCADE,
  chunk_index         integer NOT NULL,
  content             text NOT NULL,
  heading_path        text,
  page_no             integer,
  char_start          integer,
  char_end            integer,
  embedding           vector(1024) NOT NULL,
  tsv                 tsvector NOT NULL DEFAULT ''::tsvector,
  created_at          timestamptz NOT NULL DEFAULT now(),
  UNIQUE (document_version_id, chunk_index)
);
CREATE INDEX chunks_scope_idx
  ON knowledge.chunks (tenant_id, workspace_id, knowledge_base_id, document_version_id);

CREATE TABLE knowledge.knowledge_base_versions (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  knowledge_base_id uuid NOT NULL
                    REFERENCES knowledge.knowledge_bases (id) ON DELETE CASCADE,
  tenant_id         uuid NOT NULL,
  workspace_id      uuid NOT NULL,
  version_no        integer NOT NULL,
  snapshot_json     jsonb NOT NULL,
  created_by        uuid,
  published_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (knowledge_base_id, version_no)
);

CREATE TABLE knowledge.ingestion_jobs (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id         uuid NOT NULL,
  workspace_id      uuid NOT NULL,
  knowledge_base_id uuid NOT NULL,
  document_id       uuid,
  source_type       text NOT NULL CHECK (source_type IN ('file', 'url')),
  source_ref        text,
  storage_key       text,
  stage             text NOT NULL DEFAULT 'store'
                    CHECK (stage IN ('store', 'parse', 'chunk', 'embed', 'finalize')),
  progress          integer NOT NULL DEFAULT 0,
  status            text NOT NULL DEFAULT 'queued'
                    CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
  attempts          integer NOT NULL DEFAULT 0,
  last_error        text,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ingestion_jobs_status_idx ON knowledge.ingestion_jobs (status, created_at);

-- 文档版本：内容字段不可变；允许 draft → ready/failed 的状态推进。
CREATE FUNCTION knowledge.reject_version_content_change() RETURNS trigger AS $$
BEGIN
  IF NEW.checksum <> OLD.checksum
     OR NEW.storage_key <> OLD.storage_key
     OR NEW.version_no <> OLD.version_no
     OR NEW.document_id <> OLD.document_id THEN
    RAISE EXCEPTION 'document_versions content is immutable';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER document_versions_content_immutable
  BEFORE UPDATE ON knowledge.document_versions
  FOR EACH ROW EXECUTE FUNCTION knowledge.reject_version_content_change();

CREATE FUNCTION knowledge.reject_row_mutation() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'row is immutable';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER document_versions_no_delete
  BEFORE DELETE ON knowledge.document_versions
  FOR EACH ROW EXECUTE FUNCTION knowledge.reject_row_mutation();

CREATE TRIGGER knowledge_base_versions_no_update
  BEFORE UPDATE ON knowledge.knowledge_base_versions
  FOR EACH ROW EXECUTE FUNCTION knowledge.reject_row_mutation();
CREATE TRIGGER knowledge_base_versions_no_delete
  BEFORE DELETE ON knowledge.knowledge_base_versions
  FOR EACH ROW EXECUTE FUNCTION knowledge.reject_row_mutation();

-- RLS：所有表按租户隔离。
DO $$
DECLARE
  t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'knowledge_bases', 'documents', 'document_versions', 'chunks',
    'knowledge_base_versions', 'ingestion_jobs'
  ] LOOP
    EXECUTE format('ALTER TABLE knowledge.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE knowledge.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format(
      'CREATE POLICY tenant_isolation ON knowledge.%I
         FOR ALL
         USING (
           current_setting(''app.scope'', true) = ''platform''
           OR tenant_id = NULLIF(current_setting(''app.tenant_id'', true), '''')::uuid
         )
         WITH CHECK (
           current_setting(''app.scope'', true) = ''platform''
           OR tenant_id = NULLIF(current_setting(''app.tenant_id'', true), '''')::uuid
         )', t);
  END LOOP;
END
$$;

GRANT USAGE ON SCHEMA knowledge TO saas_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA knowledge TO saas_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA knowledge
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO saas_app;

-- Down Migration

ALTER DEFAULT PRIVILEGES IN SCHEMA knowledge
  REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM saas_app;
REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA knowledge FROM saas_app;
REVOKE USAGE ON SCHEMA knowledge FROM saas_app;

DROP TABLE IF EXISTS knowledge.ingestion_jobs;
DROP TABLE IF EXISTS knowledge.knowledge_base_versions;
DROP TABLE IF EXISTS knowledge.chunks;
DROP TRIGGER IF EXISTS document_versions_content_immutable ON knowledge.document_versions;
DROP TRIGGER IF EXISTS document_versions_no_delete ON knowledge.document_versions;
DROP FUNCTION IF EXISTS knowledge.reject_version_content_change();
DROP FUNCTION IF EXISTS knowledge.reject_row_mutation();
DROP TABLE IF EXISTS knowledge.document_versions;
DROP TABLE IF EXISTS knowledge.documents;
DROP TABLE IF EXISTS knowledge.knowledge_bases;
DROP SCHEMA IF EXISTS knowledge;
-- 不移除 vector 扩展：可能被其他 schema 使用。
