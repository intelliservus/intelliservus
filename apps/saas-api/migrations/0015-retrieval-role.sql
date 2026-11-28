-- Up Migration
-- 检索专用角色：RLS 策略会让非 leakproof 的 % / <=> 算子无法走索引，
-- 因此检索在 BYPASSRLS 角色下执行；该角色只有两张表的 SELECT 权限，
-- 且所有查询都显式带 tenant_id / workspace_id / document_version_id 过滤。
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'saas_retrieval') THEN
    CREATE ROLE saas_retrieval NOLOGIN BYPASSRLS;
  END IF;
END
$$;

GRANT USAGE ON SCHEMA knowledge TO saas_retrieval;
GRANT SELECT ON knowledge.chunks TO saas_retrieval;
GRANT SELECT ON knowledge.knowledge_base_versions TO saas_retrieval;

-- 应用连接以 saas_app 运行时也需要能切入该角色。
GRANT saas_retrieval TO saas_app;

-- Down Migration

REVOKE saas_retrieval FROM saas_app;
REVOKE SELECT ON knowledge.knowledge_base_versions FROM saas_retrieval;
REVOKE SELECT ON knowledge.chunks FROM saas_retrieval;
REVOKE USAGE ON SCHEMA knowledge FROM saas_retrieval;
DROP ROLE IF EXISTS saas_retrieval;
