# Design

## Context

- `scripts/migrate.py` 已实现版本表与幂等迁移，但只作为手工命令存在。
- `iam.users` 无初始数据；登录依赖已存在的 Argon2id 用户。
- `saas-api` 在 compose 中发布到 `127.0.0.1:3001`；生产控制台由 nginx 同源代理 `/api/v1`。
- Vite 开发服务器当前没有代理，`pnpm dev` 下浏览器无法访问 API。
- compose 未透传 `MODEL_API_KEY`、`MODEL_BASE_URL`、`MODEL_NAME`、`EMBEDDING_*`。

## Goals / Non-Goals

**Goals:**

- 一条可复现路径完成迁移、管理员创建与页面登录。
- 引导幂等、可重复启动，且不产生默认生产凭据。
- 不改变现有 API 合约与生产 nginx 路径。

**Non-Goals:**

- 不实现 M7 的压测、OTel、告警、限流与备份演练。
- 不实现业务演示数据 seed（租户/Agent 等由页面创建）。
- 不实现多副本迁移协调或在线迁移编排。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 迁移时机 | 应用 lifespan / 容器入口 | **容器入口脚本** | 测试与多进程不隐式改 schema；部署仍可单独执行迁移 |
| 引导触发 | 自动创建 / 显式环境变量 | **显式 `BOOTSTRAP_ADMIN_*`** | 无配置即不创建，避免生产误建账号 |
| 密码来源 | 代码默认值 / 环境变量 | **环境变量** | 默认凭据不进入镜像与代码 |
| 已存在账号 | 覆盖 / 跳过 | **跳过** | 避免重启重置管理员密码 |
| 开发代理 | 绝对 URL / Vite proxy | **Vite proxy** | 保持与生产同源的 `/api/v1` 语义 |
| 模型变量 | 硬编码 / `.env` 透传 | **compose 透传空默认值** | 本地可按需启用真实模型，缺省不注入密钥 |

### 启动编排

```text
container start
  -> scripts/entrypoint.sh
       -> python scripts/migrate.py      # 幂等；失败退出非 0
       -> python scripts/seed.py         # 无 BOOTSTRAP_ADMIN_* 时直接退出 0
       -> exec uvicorn saas_api.main:app
```

`migrate.py` 保持现有 CLI；`seed.py` 复用 `auth.password.hash_password`，用 psycopg 直接写入 `iam.users`（`is_platform_admin=true`、`status='active'`），按 `lower(email)` 判重。Worker 不执行迁移或 seed，只依赖 API 完成后的 schema。

### 开发代理

`vite.config.ts` 增加：

```text
server.proxy['/api/v1'] -> VITE_API_PROXY or http://127.0.0.1:3001
```

该配置只在 `vite`/`vite preview` 生效，不进入静态构建产物。

## Risks / Trade-offs

- **入口自动迁移**：多副本同时启动可能竞争迁移；当前 compose 为单副本，风险可接受，后续可加 advisory lock。
- **本地默认关闭 seed**：首次启动前必须填 `.env`，多一步配置，但避免默认弱口令暴露在局域网。
- **模型变量为空**：依赖模型的 Run 仍会失败；页面管理面验收不受影响，真实回复需自行配置密钥。
- **迁移失败即退出**：服务不可用但不会带病运行，符合“宁可失败也不半迁移”的原则。
