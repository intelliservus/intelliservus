-- Up Migration
-- 自治与审批权限点。

INSERT INTO iam.permissions (key, description) VALUES
  ('run:confirm',  '确认、修改或拒绝 AI 草稿'),
  ('tool:approve', '审批需要人工确认的工具执行')
ON CONFLICT (key) DO NOTHING;

INSERT INTO iam.role_permissions (role_id, permission_key)
SELECT r.id, p.key
  FROM iam.roles r
  JOIN iam.permissions p
    ON (r.name = 'tenant_admin' AND p.key IN ('run:confirm', 'tool:approve'))
    OR (r.name = 'agent' AND p.key = 'run:confirm')
ON CONFLICT DO NOTHING;

-- Down Migration

DELETE FROM iam.role_permissions
 WHERE permission_key IN ('run:confirm', 'tool:approve');

DELETE FROM iam.permissions
 WHERE key IN ('run:confirm', 'tool:approve');
