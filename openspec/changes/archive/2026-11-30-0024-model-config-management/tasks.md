# Tasks

## 1. 数据与权限

- [x] 1.1 新增 `0031-model-config-schema.sql`：`model.providers` 与 `model.configs`，含唯一约束、状态检查与 `saas_app` 授权。验证：迁移可上/下滚，外键与唯一约束生效。
- [x] 1.2 新增 `0032-model-permissions.sql`：`model:read` / `model:manage`，授予平台管理员。验证：权限测试通过，租户角色不获得。

## 2. 服务端

- [x] 2.1 新增 `model_gateway/repositories.py`：供应商与配置的创建、列表、按 ID 查询。验证：单测覆盖唯一冲突与外键。
- [x] 2.2 新增 `model_gateway/config_dto.py`、`config_service.py`、`config_router.py`：4 个端点、凭证信封加密与掩码、base URL 校验、审计。验证：接口测试覆盖成功、重复、非法供应商、非平台 403、未认证 401。
- [x] 2.3 在 `app.py` 注册路由，并把 `model:read`/`model:manage` 加入 `PLATFORM_PERMISSIONS`。验证：`/auth/me` 对平台管理员返回新权限。

## 3. 契约与文档

- [x] 3.1 更新 `packages/api-contracts/openapi.yaml` 并生成类型。验证：`generate` 后 diff 干净、`pnpm typecheck` 通过。
- [x] 3.2 更新事实源 §12.3、附录 B 与 `openspec/specs/model-gateway/spec.md`。验证：`openspec validate --strict` 通过。
