# Tasks

## 1. 数据与权限

- [x] 1.1 编写 `0017-tooling-schema.sql`：`tooling` schema 的 tools / tool_versions（不可变触发器）/ tool_credentials / agent_tool_bindings / tool_executions（唯一约束与状态检查）/ `audit.outbound_request_audits`，并启用 FORCE RLS。验证：在本地库执行 `uv run python scripts/migrate.py`，新增迁移测试断言唯一约束、版本不可修改与 RLS 隔离。
- [x] 1.2 编写 `0018-tooling-permissions.sql`：插入 `tool:read` / `tool:manage` 并回填 tenant_admin / agent / viewer 角色。验证：权限测试断言各角色获得的权限点，Down Migration 可回滚。
- [x] 1.3 更新 `tests/support.py` 的 TRUNCATE 列表与测试夹具，覆盖 tooling 与 outbound 审计表。验证：既有 `uv run pytest` 全量通过。

## 2. 工具定义、绑定与凭证

- [x] 2.1 新增 `modules/tooling/model.py`、`schema.py`、`repositories.py`：工具/版本的规范化、`checksum`、JSON Schema 校验（禁远程 `$ref`），并添加 `jsonschema` 依赖。验证：单元测试覆盖版本创建、checksum 稳定性、非法 Schema 与远程引用拒绝。
- [x] 2.2 新增 `service.py`、`dto.py`、`router.py`：`GET/POST /workspaces/{id}/tools`、`POST /tools/{id}/versions`，校验 `tool:read` / `tool:manage`。验证：接口测试覆盖创建、重名 409、跨租户 404/403、权限缺失 403 与审计。
- [x] 2.3 在 `agent_management` 创建版本时校验 `tool_version_ids` 并写入 `agent_tool_bindings`（记录作用域与工具风险等级）。验证：测试覆盖有效绑定、停用/不存在、跨租户、空列表，且失败不创建版本。
- [x] 2.4 新增 `credentials.py` 与凭证端点 `POST /tools/{id}/credentials`、`DELETE /tools/{id}/credentials/{credential_id}`：复用 `SecretStore`（scope `tool_credential`）、掩码、轮换双活与立即吊销。验证：测试断言响应不含明文、吊销后执行拒绝、轮换窗口内旧凭证仍可用。

## 3. 执行链

- [x] 3.1 新增 `outbound.py`：`OutboundGateway` 端口与 `RestrictedHttpConnector`（scheme/端口、全部 IP 校验、连接绑定已校验 IP + `sni_hostname`、跳转 ≤5 且逐次复验、15s、5MB、写回 `outbound_request_audits`）。验证：SSRF 测试覆盖回环、私网、链路本地、组播、保留地址、云元数据、IPv6、跨 scheme 跳转、超限与 DNS 重绑定。
- [x] 3.2 新增 `identity.py`：`IdentityCheck` 端口与 `ConservativeIdentityCheck`（需要身份 → `IDENTITY_INSUFFICIENT`，需要归属 → `RESOURCE_NOT_OWNED`，未声明则通过）。验证：单元测试覆盖第 4/5 步的通过与拒绝，并确认不发起网络请求。
- [x] 3.3 新增 `chain.py`：十步有序校验与纯函数风险矩阵（ALLOW / MOCK / CONFIRMATION_REQUIRED / DENY）。验证：每个步骤至少一条负向用例返回对应错误码，并断言多条件同时失败时返回最靠前的错误码。
- [x] 3.4 新增 `executor.py`：幂等键计算、唯一约束单飞、状态迁移（含 `MOCKED` 终态）、响应 Schema 校验、字段白名单脱敏、拒绝/失败审计。验证：AC-TOOL-01/02/03 对应测试通过——重复键只产生一次副作用，A0 R2 为 `MOCKED` 且无网络请求，A0/A2 的 R3 与 A1 的 R2/R3 分别返回 `RISK_NOT_ALLOWED` / `CONFIRMATION_REQUIRED`。
- [x] 3.5 实现 `TIMEOUT_UNKNOWN`：超时不重试、置 `review_status=pending`，提供核查结论写回的执行器方法。验证：AC-TOOL-04 测试断言超时后无第二次请求，写回结论后同键按结论处理。
- [x] 3.6 新增 `POST /tools/{id}/test`：完整校验与出站检查、`is_test=true`、随机幂等键、要求 `tool:manage`。验证：测试覆盖成功返回脱敏摘要、出站拦截 403、测试记录不被 Run 引用。

## 4. 运行时接入

- [x] 4.1 扩展 `model_gateway.providers` 与网关：`ChatRequest.tools`、`ChatResult.tool_calls/stop_reason`，Anthropic 用 `tools`/`tool_use`，OpenAI 兼容用 `tools`/`tool_calls`，用量照常记账。验证：两个供应商的请求/响应契约测试通过，纯文本调用保持兼容。
- [x] 4.2 扩展 `agent_runtime`：`prepare → decide → (tools → decide)* → generate` 有界循环（最多 3 轮），工具结果按 2,000 tokens 预算与字段白名单作为独立数据块注入。验证：测试覆盖一轮与多轮调用、预算裁剪与数据块隔离，历史行为回归不变。
- [x] 4.3 运行时 A0 策略与追溯：R0/R1 执行、R2 注入 `MOCKED` 计划、R3 拒绝，失败不阻断最终建议；Run 保存工具调用摘要并经 `GET /agent-runs/{id}` 返回。验证：集成测试断言各风险等级行为、`TIMEOUT_UNKNOWN` 标记待核查且无重试、摘要可读。

## 5. 契约、文档与回归

- [x] 5.1 更新 `packages/api-contracts/openapi.yaml` 并重新生成 `schema.d.ts`；`src/api/errors.ts` 增加工具与出站错误码映射；同步事实源 §3.2/§3.3、§4.3（`MOCKED`）、§12.3、附录 B 与 §20.9。验证：`pnpm --filter @intelliservus/api-contracts generate` 后 `git diff` 仅含预期改动，`pnpm typecheck` 通过。
- [x] 5.2 全量回归：`uv run ruff check .`、`uv run mypy`、`uv run pytest`、`pnpm lint`、`pnpm typecheck`、`pnpm test`。验证：命令全部通过，A0 端到端用例（入站消息 → Run → 只读工具真实执行 → 建议）通过。

## Workflow follow-up

- 审阅完成后运行 `openspec-archive-change 0011-tool-execution` 并同步主 specs。
- 归档后按用户指示提交；未明确要求时不要执行 git 写操作。
