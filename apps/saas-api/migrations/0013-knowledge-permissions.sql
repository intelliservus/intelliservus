-- Up Migration
-- 知识库权限点，并回填存量租户角色。

INSERT INTO iam.permissions (key, description) VALUES
  ('knowledge:read',   '查看知识库、文档与版本'),
  ('knowledge:manage', '创建知识库、上传文档与发布版本')
ON CONFLICT (key) DO NOTHING;

INSERT INTO iam.role_permissions (role_id, permission_key)
SELECT r.id, p.key
  FROM iam.roles r
  JOIN iam.permissions p
    ON (r.name = 'tenant_admin' AND p.key IN ('knowledge:read', 'knowledge:manage'))
    OR (r.name = 'agent' AND p.key = 'knowledge:read')
ON CONFLICT DO NOTHING;

-- Down Migration

DELETE FROM iam.role_permissions
 WHERE permission_key IN ('knowledge:read', 'knowledge:manage');

DELETE FROM iam.permissions
 WHERE key IN ('knowledge:read', 'knowledge:manage');
