# Tasks

## 1. 启动与迁移

- [x] 1.1 新增 `scripts/entrypoint.sh`：先执行 `python scripts/migrate.py`，失败即退出非 0；成功后 `exec uvicorn saas_api.main:app`。验证：迁移失败时容器不监听端口。
- [x] 1.2 更新 `apps/saas-api/Dockerfile` 使用入口脚本；`saas-worker` 仍只启动 Worker，不执行迁移或 seed。验证：compose 中两个服务命令正确。
- [x] 1.3 调整 compose healthcheck 的 `start_period` 以覆盖首次迁移耗时。验证：空库启动时健康检查不误判。

## 2. 管理员引导

- [x] 2.1 新增 `scripts/seed.py`：读取 `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` / `BOOTSTRAP_ADMIN_NAME`，用现有 `hash_password` 创建 `is_platform_admin=true` 的活跃用户；按 `lower(email)` 判重，已存在则跳过且不改密码。验证：日志不含明文密码。
- [x] 2.2 未提供邮箱或密码时 `seed.py` 直接退出 0，不创建任何账号。验证：空配置启动无副作用。
- [x] 2.3 新增 `tests/test_seed.py`（需要 `TEST_DATABASE_URL`）：覆盖创建、重复执行、已存在密码不变、缺少配置跳过。验证：`uv run pytest tests/test_seed.py` 通过。

## 3. 本地 compose 与配置

- [x] 3.1 `docker-compose.yml` 向 `saas-api` 透传 `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` / `BOOTSTRAP_ADMIN_NAME`，默认值为空。验证：未配置时不创建账号。
- [x] 3.2 向 `saas-api` 与 `saas-worker` 透传可选 `MODEL_BASE_URL`、`MODEL_API_KEY`、`MODEL_NAME`、`MODEL_TIMEOUT_SECONDS`、`EMBEDDING_PROVIDER`、`EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY`、`EMBEDDING_MODEL`，默认值为空。验证：`.env` 配置后容器内可见。
- [x] 3.3 更新 `.env.example`：说明本地引导凭据仅用于开发、留空则不创建账号，并列出可选模型/嵌入变量。验证：按模板配置后 compose 可启动。

## 4. 开发代理

- [x] 4.1 `vite.config.ts` 增加 `server.proxy['/api/v1']`，目标为 `VITE_API_PROXY` 或 `http://127.0.0.1:3001`。验证：`pnpm dev` 下登录请求可达。
- [x] 4.2 确认生产构建不包含代理配置。验证：`pnpm build` 产物无代理目标地址。

## 5. 验收与文档

- [x] 5.1 空卷执行 `docker compose up -d --build`，用引导账号登录控制台并创建租户、工作空间与 Agent。验证：页面路径可完成，无需手工 SQL。
- [x] 5.2 更新事实源 §19（本地启动与验收步骤）与 §20.4（加入 `0036-local-bootstrap`）。验证：步骤可从零复现。
- [x] 5.3 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`、`uv run pytest`、`openspec validate --strict`。验证：全部通过。

## Workflow follow-up

- 归档后把 `local-bootstrap` 需求合并到主规格。
- 后续如需多副本部署，再补迁移 advisory lock。
