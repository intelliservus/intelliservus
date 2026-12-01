# Proposal

## Why

当前仓库具备 M0–M4 的后端能力与控制台页面，但没有一条可复现的“装起来 → 登录 → 在页面验收”的路径：容器不会自动执行迁移，`iam.users` 为空且没有引导脚本，Vite 开发服务器也没有 `/api/v1` 代理。结果是功能代码存在，却无法在真实页面上完成一次基本闭环验收。先交付本地引导切片，避免为了页面验收而等待 M7 的生产化任务。

## What Changes

- 容器启动时自动执行幂等迁移；迁移失败时容器不进入服务状态。
- 新增幂等管理员引导：仅当显式配置 `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` 且环境允许时创建平台管理员；已存在用户不覆盖密码。
- `docker-compose.yml` 的本地默认配置启用引导，并透传可选的模型/嵌入变量（`MODEL_API_KEY`、`MODEL_BASE_URL`、`MODEL_NAME`、`EMBEDDING_*`），使真实调用可在 `.env` 中开启。
- Vite 开发服务器为 `pnpm dev` 增加 `/api/v1` 代理到本地 `saas-api`。
- 更新 `.env.example`、事实源与本地启动说明。
- **BREAKING**：无。默认生产环境不自动创建账号；现有部署行为保持不变。

## Capabilities

### New Capabilities

- `local-bootstrap`：本地/开发环境的可重复启动行为，包括自动迁移、管理员引导、API 可达性与安全边界。

### Modified Capabilities

（无）

## Impact

- `apps/saas-api`：启动入口/容器脚本、迁移调用、seed 脚本、配置校验、测试。
- `apps/web-console`：`vite.config.ts` 开发代理。
- `docker-compose.yml`、`.env.example`：本地默认值与可选模型变量。
- `docs/项目开发文档.md` §14/§19/§20.4（本地文档，不提交）。
- 不新增业务端点，不改变现有 API 合约。
