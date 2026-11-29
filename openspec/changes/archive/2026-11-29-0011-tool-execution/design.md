# Design

## Context

`0006` 已把 AgentVersion 快照中的 `tool_version_ids` 固定为空列表，并在 `agent_management.snapshot` 中校验其形状但从不解析内容；`0007` 的 A0 Run 只做一次模型调用；`0010` 的网关 `ChatRequest`/`ChatResult` 只有纯文本，没有工具定义与工具调用。`channel_mapping.secrets.SecretStore` 提供 AES-GCM 信封加密，`knowledge.urls` 提供 0008 的最小 URL 守卫（其 DNS 校验与 httpx 连接分离，不满足 §9.5）。`audit.audit_logs` 已存在，`audit.outbound_request_audits` 尚未建立。

约束：ADR-006（身份凭证）与 ADR-009（统一出站）仍待定，`0012`/`0013` 才关闭；本变更以端口 + 保守实现落地，不得让生产代码依赖未关闭 ADR 的具体决策。

## Goals / Non-Goals

**Goals:**

- 工具定义、不可变版本、绑定、凭证、执行记录与固定校验链可独立测试，Agent 运行时经端口调用。
- A0 下 R0/R1 真实执行、R2 只出计划、R3 阻断，行为由确定性代码保证，不依赖模型自评。
- 幂等与 `TIMEOUT_UNKNOWN` 语义在数据库层可验证（唯一约束 + 状态机），不靠内存去重。
- 出站连接器做到"校验与连接同一组件、连接绑定已校验 IP"，即使只是过渡实现。

**Non-Goals:**

- 不实现客户身份（T0–T3）与凭证颁发；身份端口默认拒绝需要身份的工具。
- 不实现 §9.5 的并发/QPS 全局限额、代理模式与统一迁移（`0013`）。
- 不实现 A1/A2 的确认、审批与二次认证（`0014`）。
- 不实现工具定义的控制台页面、方案包导入、工具级计费。

## Decisions

### 1. 模块与端口：`modules/tooling/` 拥有 tooling schema，运行时只经端口调用

新增 `modules/tooling/`，包含 `model.py`（枚举与规范化）、`schema.py`（JSON Schema 校验）、`repositories.py`、`credentials.py`、`outbound.py`（端口 + 最小连接器）、`identity.py`（端口 + 保守实现）、`chain.py`（校验链）、`executor.py`、`service.py`、`dto.py`、`router.py`。

`AgentRunService` 接收 `ToolExecutor` 协议（`execute(...) -> ToolCallOutcome`），由 `worker.py` 组装注入；运行时不读写 `tooling.*` 表，仅通过执行器与只读摘要。理由：避免跨模块写表，也让 `0012`/`0013` 替换端口实现时运行时无需改动。

替代方案：运行时直接 import `tooling.repositories`。否决——会把 schema 细节与执行语义耦合进运行时，端口替换成本高。

### 2. 端口与过渡实现

- `IdentityCheck.check(context) -> CheckResult`：`context` 含租户、工作空间、客户引用、工具版本声明的 `identity_level` 与 `ownership_required`。过渡实现 `ConservativeIdentityCheck`：声明了身份等级的工具一律返回 `IDENTITY_INSUFFICIENT`，声明了资源归属的一律返回 `RESOURCE_NOT_OWNED`；未声明则通过。`0012` 注册真实实现，端口契约不变。
- `OutboundGateway.send(request) -> OutboundResponse`：负责 §9.5 的子集与 `audit.outbound_request_audits`。过渡实现 `RestrictedHttpConnector`。`0013` 用统一连接器替换，并把 `knowledge.urls` 迁入。

端口以构造注入而非全局单例，测试可替换为内存实现。理由：§18 允许接口占位；同时保证保守失败（fail-closed）。

### 3. 数据模型：两个迁移

`0017-tooling-schema.sql`：

- `tooling.tools`（id, tenant_id, workspace_id, name, status, created_by, timestamps；`UNIQUE (workspace_id, name)`）。
- `tooling.tool_versions`（id, tool_id, tenant_id, workspace_id, version_no, method, url_template, request_schema jsonb, response_schema jsonb, risk_level, identity_level, ownership_required, timeout_ms, retry_policy jsonb, checksum, created_by；`UNIQUE (tool_id, version_no)`；`BEFORE UPDATE/DELETE` 触发器拒绝修改）。
- `tooling.tool_credentials`（id, tool_id, tenant_id, workspace_id, ciphertext bytea, mask, status, rotated_from, last_used_at, revoked_at；`UNIQUE (tool_id) WHERE status='active'`）。
- `tooling.agent_tool_bindings`（agent_version_id, tool_version_id, tenant_id, workspace_id, max_risk_level, created_at；`PRIMARY KEY (agent_version_id, tool_version_id)`）。
- `tooling.tool_executions`（id, tenant_id, workspace_id, agent_run_id, conversation_id, tool_version_id, idempotency_key, state, step, deny_code, input_summary jsonb, output_summary jsonb, latency_ms, response_bytes, trace_id, is_test, review_status, review_note, created_at, finished_at；`UNIQUE (tool_version_id, idempotency_key)`；状态检查约束）。
- `audit.outbound_request_audits`（id, tenant_id, workspace_id, agent_run_id, execution_id, module, url_masked, resolved_ips, redirect_chain jsonb, decision, status, latency_ms, block_reason, created_at）。
- RLS：所有表 `ENABLE/FORCE ROW LEVEL SECURITY`，策略与既有 `usage_ledger` 一致（platform 或 `app.tenant_id`）。

`0018-tooling-permissions.sql`：`tool:read`（tenant_admin、agent、viewer）、`tool:manage`（tenant_admin），并回填角色；执行器不引入新的用户权限点。

替代方案：把凭证放在 `integration.secrets`。否决——凭证生命周期（轮换、吊销、最后使用时间）与工具绑定，放在 tooling 更内聚；密文仍由同一 `SecretStore` 加密。

### 4. 校验链实现为有序检查列表

`chain.py` 定义 `Check(step: int, run: Callable[[ValidationContext], Failure | None])` 的有序元组，`run_chain` 顺序执行并在第一个 `Failure(code, status)` 处停止；`ValidationContext` 携带已加载的 tool/version/binding/agent version/自治等级/参数/幂等键。

- 第 1–3 步在单个事务内读取，跨租户或不归属当前工作空间统一返回 `TOOL_SCOPE_DENIED`，不区分"不存在"与"无权限"。
- 第 4–5 步委托 `IdentityCheck`；第 9 步委托 `OutboundGateway.validate_target`（连接前校验）。
- 第 6–7 步用纯函数 `risk_decision(risk, autonomy)` 返回 `ALLOW | MOCK | CONFIRMATION_REQUIRED | DENY`；`CONFIRMATION_REQUIRED` 在 `0014` 之前直接拒绝。
- 第 10 步在插入执行记录后由唯一约束判定：插入成功即通过；冲突则读取既有记录，终态返回其结果，非终态返回 409 `IDEMPOTENCY_CONFLICT`。

`DENIED` 与 `FAILED` 均写 `audit.audit_logs`；已经过第 9 步（即曾尝试出站）时额外写 `outbound_request_audits`。理由：§9.2 的顺序是硬要求，列表结构让顺序在代码中显式可见并可逐项测试。

### 5. 状态机扩展：新增 `MOCKED` 终态

§4.3 的状态机没有"只记录计划"的表示。A0 下 R2 工具必须留痕但不得发起请求，用 `DENIED` 会与"被禁止"混淆，用 `SUCCEEDED` 会伪造结果。因此 `tool_executions.state` 增加 `MOCKED`（终态），记录计划或 Mock 摘要，`finished_at` 立即写入。

这偏离事实源 §4.3 的图形，实施时必须同步更新 `docs/项目开发文档.md` §4.3（新增 `MOCKED` 与 `NEEDS_CONFIRMATION` 保留说明）。替代方案：不建执行记录，只在 Run 里存计划——否决，无法用唯一约束与审计覆盖 A0 写操作。

### 6. 幂等键与执行记录

幂等键按 §9.4 计算：`business_action_ref` 由运行时传入（默认 `agent_run:{run_id}`），参数先按 Schema 补默认值再用 `json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False)` 规范化，最后 `sha256("tenant|workspace|tool_version|ref|canonical")`。先插入 `REQUESTED` 记录（`ON CONFLICT DO NOTHING`）取得单飞权，再推进状态。测试端点使用 `is_test=true` 与随机 `idempotency_key`，不污染业务动作。

### 7. 出站最小连接器

`RestrictedHttpConnector.send`：

1. 仅 http/https，端口 80/443（与 ToolVersion 声明一致）。
2. `getaddrinfo` 解析全部地址并逐个校验：拒绝 `is_private`、`is_loopback`、`is_link_local`、`is_multicast`、`is_reserved`、`is_unspecified`，以及 169.254.169.254 / fd00:ec2::254 等元数据地址。
3. 连接使用已校验 IP：请求 URL 以 IP 构造，同时设置 `Host` 头与 httpx 扩展 `sni_hostname`，使 TLS 校验仍针对原主机名；禁止再次解析。
4. 手动处理 301/302/303/307/308，每次跳转重新执行第 1–3 步，最多 5 次，禁止跨 scheme 降级。
5. 流式读取并在 5MB 截断报 `OUTBOUND_SIZE_EXCEEDED`；总超时 15s。
6. 每次尝试写一条 `outbound_request_audits`，含脱敏 URL、解析 IP、跳转链、判定与耗时。

连接器把"校验结果"与"实际连接地址"绑定在同一函数内，满足 §9.5 的实现约束。知识抓取的守卫**本次不迁移**，`0013` 统一时再处理——这是已知且显式的缺口，M3 的 AC-OSS-01 由 `0013` 收口。

### 8. 凭证

复用 `SecretStore`，`scope="tool_credential"`、`ref_key=credential_id`；密文存 `tool_credentials.ciphertext`，掩码只保留末 4 位。轮换写入新行并把旧行置为 `rotating`（双活窗口由 `last_used_at` 与配置窗口判定），吊销写 `revoked_at` 并立即拒绝。解密只发生在 `executor` 组装请求头的瞬间，请求日志只记录凭证标识。

### 9. 运行时接入：模型工具调用 + 有界循环

- 网关 `ChatRequest` 增加 `tools: list[ToolSpec] | None`，`ChatResult` 增加 `tool_calls: list[ToolCall]` 与 `stop_reason`；Anthropic 用 `tools` 与 `tool_use`，OpenAI 兼容用 `tools` 与 `tool_calls`。
- 运行时图改为 `prepare → decide → (tools → decide)* → generate`，最多 3 轮工具调用；每轮经 `ToolExecutor`，结果以 2,000 tokens 预算的数据块注入，按白名单取字段。
- A0 策略在 `ToolExecutor` 内判定（风险矩阵），运行时只负责"调用/不调用"；R2 返回 `MOCKED` 计划，运行时把计划文本作为普通数据注入，不伪造结果。
- `TIMEOUT_UNKNOWN` 只记录并标记待核查，循环继续且不重试。

替代方案：让模型直接生成 HTTP 请求。否决——违反"模型不能提供任意 URL"。

### 10. 测试端点与权限

`POST /tools/{id}/test` 走完整校验链与出站检查，`is_test=true`，不要求 AgentVersion 绑定（测试针对工具本身），但要求 `tool:manage`。内部执行契约 `POST /internal/v1/tools/{toolVersionId}/execute` 按 ADR-005 保持进程内实现，端点不作为本变更交付物（与检索一致）。

## Risks / Trade-offs

- **端口过渡实现与真实实现的语义漂移** → 端口契约测试由 `0011` 建立，`0012`/`0013` 的实现必须复用同一组 contract tests。
- **`MOCKED` 状态偏离 §4.3** → 实施时同步更新事实源 §4.3 与附录；控制台/统计读取方需识别新状态。
- **httpx `sni_hostname` 依赖底层 httpcore 行为** → 用自定义 transport 的单测覆盖 TLS/Host 绑定；若不可用，退回 httpcore 直接建连（设计已留出单函数边界）。
- **工具结果仍可能携带提示注入** → 保持数据块隔离与字段白名单，且工具结果在裁剪顺序中优先被丢弃。
- **A0 只读工具真实出站带来外部依赖故障** → 超时/失败只影响该次调用，Run 继续生成；`TIMEOUT_UNKNOWN` 不重试。
- **知识抓取仍用自己的守卫** → 显式记录为 `0013` 的迁移项，M3 完成前 AC-OSS-01 不宣称通过。
- **jsonschema 依赖新增** → 仅用于参数与响应校验，锁版本，schema 中禁用远程 `$ref`（`Registry` 只允许本地定义）。

## Migration Plan

1. 应用 `0017`/`0018` 迁移；回滚按 down migration 删除 tooling schema 与权限点（无存量数据依赖）。
2. 部署顺序：API/worker 同镜像发布，先迁移后启动；工具 CRUD 与执行器上线后，AgentVersion 发布校验才会生效——旧版本快照的 `tool_version_ids` 均为空，无需回填。
3. 回滚：禁用工具（`status=disabled`）即可让所有绑定的执行返回 `TOOL_NOT_FOUND`；数据库回滚丢弃 `tooling` 数据不影响既有 Run 与知识库。
