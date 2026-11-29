# Proposal

## Why

M3 要求 Agent 能调用受控业务工具，但当前 AgentVersion 快照里的 `tool_version_ids` 恒为空数组，平台没有工具定义、绑定、凭证与执行记录。没有这一层，R0–R3 工具无法被约束，`0012`（客户身份）与 `0013`（统一出站）也就缺少要保护与接入的执行主体。

## What Changes

- 新增 `modules/tooling/`：Tool / ToolVersion 的创建与不可变版本、AgentToolBinding、加密凭证、执行服务与查询端点。
- 工具定义：名称、描述、方法、目标地址模板、参数/响应 JSON Schema、风险等级、超时、重试策略、启用状态；模型只能从 ToolVersion 的静态地址或受控模板变量取值，不能提供任意 URL。
- 执行校验链：按 §9.2 固定顺序执行 10 步校验，每步失败返回对应错误码并记录 `ToolExecution`；响应再经 Schema 校验与脱敏后返回。
- 风险矩阵：实现 R0–R3 × A0–A2 判定；A0 下 R2 只记录计划/Mock、R3 禁止；需要确认或审批的路径以 `CONFIRMATION_REQUIRED` 阻断，确认流留给 `0014`。
- 幂等与未知结果：按 §9.4 计算幂等键并以 `(tool_version_id, idempotency_key)` 唯一约束保证真实副作用一次；超时进入 `TIMEOUT_UNKNOWN` 并列入核查队列，禁止自动重试。
- 端口占位：身份校验（第 4/5 步）与出站执行（第 9 步）以端口抽象，`0011` 内置保守实现——身份端口在工具声明需要客户身份时返回 `IDENTITY_INSUFFICIENT`，出站端口提供最小受限连接器；`0012`/`0013` 到位后替换为真实实现。
- AgentVersion 发布校验：`tool_version_ids` 必须是本工作空间内启用工具的有效版本，且绑定关系的最大风险等级不越界。
- Agent 运行时接入：A0 Run 可发起工具调用（R0/R1 受控只读），工具结果作为独立数据块注入上下文；R2 只记录计划不执行。
- 新增权限点与迁移：`tooling` schema、RLS、`audit.outbound_request_audits`、`tool:read` / `tool:manage`。

## Capabilities

### New Capabilities

- `tool-execution`：工具定义与不可变版本、Agent 绑定、凭证引用、固定校验链、风险矩阵、幂等与未知结果、出站目标检查、受控结果返回。

### Modified Capabilities

- `agent-management`：AgentVersion 发布时校验工具版本绑定，快照中的 `tool_version_ids` 指向本工作空间内有效且风险受控的工具版本。
- `agent-runtime`：A0 Run 按快照绑定发起工具调用，注入受控结果并在 A0 下限制写操作。

## Impact

- **代码**：新增 `modules/tooling/`；`agent_management` 增加绑定校验；`agent_runtime` 增加工具调用节点与上下文块；`common/errors.py`、`api/errors.ts` 扩充工具与出站错误码。
- **数据**：新增 `tooling` schema（tools、tool_versions、tool_credentials、tool_executions）与 `audit.outbound_request_audits`（如尚未建立）。
- **配置**：工具执行超时、响应大小上限、并发/QPS 上限、`SECRET_ENCRYPTION_KEY` 复用。
- **接口**：新增 `GET/POST /workspaces/{id}/tools`、`POST /tools/{id}/versions`、`POST /tools/{id}/test`、`POST /tools/{id}/credentials`、`DELETE /tools/{id}/credentials/{credential_id}`；`POST /internal/v1/tools/{toolVersionId}/execute` 按 ADR-005 保持进程内实现，端点仅作契约保留。
- **文档**：事实源 §3.3、§9、§12.3/§12.4、附录 B、§20.9；ADR-006/ADR-009 保持待定，本变更只落端口与保守实现。
- **前置依赖**：`0006`（AgentVersion 快照）、`0007`（Runtime 图）、`0010`（网关与错误结构）。
- **后续依赖**：`0012` 替换身份端口；`0013` 替换出站端口并统一知识抓取；`0014` 接入确认与审批流。

## Out of Scope

- **不做客户身份与 T0–T3 凭证**：属于 `0012`，本变更只定义身份端口与 `IDENTITY_INSUFFICIENT` / `RESOURCE_NOT_OWNED` 的返回路径。
- **不做完整 §9.5 统一出站组件**：属于 `0013`；本变更的最小受限连接器只覆盖工具执行必需的控制，并在设计中明确将被替换。
- **不做确认与审批流**：A1/A2 的 `NEEDS_CONFIRMATION` 状态迁移与二次认证属于 `0014`。
- **不做方案包工具安装**：`tools/*.yaml` 的导入与校验属于 `0018`/`0019`。
- **不做控制台工具管理页面**：延续 API-only 节奏。
- **不做工具调用的计费与成本**：工具调用不进入 `usage_ledger`。
