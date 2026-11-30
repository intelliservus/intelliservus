-- Up Migration
-- 模型配置权限点。平台管理员通过 PLATFORM_PERMISSIONS 获得，租户角色不授予。

INSERT INTO iam.permissions (key, description) VALUES
  ('model:read',   '查看模型供应商与模型配置'),
  ('model:manage', '创建模型供应商与模型配置')
ON CONFLICT (key) DO NOTHING;

-- Down Migration

DELETE FROM iam.permissions
 WHERE key IN ('model:read', 'model:manage');
