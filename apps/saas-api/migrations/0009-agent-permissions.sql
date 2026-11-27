-- Up Migration
-- Agent 权限点，并回填存量租户角色。

INSERT INTO iam.permissions (key, description) VALUES
  ('agent:read',   '查看 Agent 草稿、版本与发布状态'),
  ('agent:manage', '创建与编辑 Agent、发布与回滚版本')
ON CONFLICT (key) DO NOTHING;

INSERT INTO iam.role_permissions (role_id, permission_key)
SELECT r.id, p.key
  FROM iam.roles r
  JOIN iam.permissions p
    ON (r.name = 'tenant_admin' AND p.key IN ('agent:read', 'agent:manage'))
    OR (r.name = 'agent' AND p.key = 'agent:read')
ON CONFLICT DO NOTHING;

-- Down Migration

DELETE FROM iam.role_permissions
 WHERE permission_key IN ('agent:read', 'agent:manage');

DELETE FROM iam.permissions
 WHERE key IN ('agent:read', 'agent:manage');
