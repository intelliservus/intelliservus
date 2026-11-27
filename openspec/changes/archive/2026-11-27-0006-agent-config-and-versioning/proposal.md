# Proposal

## Why

M1 还差最后一块：Agent 的草稿、版本、发布与回滚（AC-AGENT-01/02）。当前 `agent` schema 为空，`packages/api-contracts` 也没有任何 Agent 端点，`0007-agent-runtime-a0` 因此没有可固定的 `AgentVersion` 快照作为运行输入——Runtime 的每一步都要求"加载 AgentVersion 并固定本次运行"（§3.4、§7.1）。

同时 `0005` 在 `support.channels` 上预留的 `default_agent_id` 一直是空列，渠道与 Agent 之间没有绑定关系，`0007` 无法判断"这条消息该由哪个 Agent 处理"。

## What Changes

- 建立 `agent` schema：`agent.agents`（草稿配置 + `active_version_id`）与 `agent.agent_versions`（不可变快照 + `checksum`），两表启用 RLS。
- 用数据库触发器禁止 `agent_versions` 的 UPDATE/DELETE，把"版本不可变"做成结构性约束，而不只依赖服务层。
- 提供 Agent 管理端点：`GET/POST /workspaces/{id}/agents`、`GET/PATCH /agents/{id}`、`POST /agents/{id}/versions`、`POST /agents/{id}/publish`、`POST /agents/{id}/rollback`、`GET /agents/{id}/versions`。
- 快照结构带 `schema_version`，固化当前已存在的配置（指令、SOP、模型参数、自治等级、接管策略）并为知识库/工具/身份/评测引用保留可空字段；`checksum` 用规范化 JSON 计算。
- 发布与回滚都只移动 `active_version_id` 并写审计，历史快照不被修改。
- 新增权限点 `agent:read` / `agent:manage`，并回填存量租户角色。
- `PATCH /channels/{id}` 支持 `default_agent_id`，只能绑定本 Workspace 已发布的 Agent；为 `support.channels.default_agent_id` 补外键。
- 扩展 `packages/api-contracts/openapi.yaml` 并重新生成类型。

## Capabilities

### New Capabilities

- `agent-management`：Agent 草稿、不可变版本快照、发布与回滚、快照完整性校验与授权隔离。

### Modified Capabilities

- `channel-mapping`：新增"渠道绑定默认 Agent"要求——渠道可指向本 Workspace 的已发布 Agent，绑定变更同样受租户隔离与唯一性约束。

## Impact

- **代码**：`apps/saas-api` 新增 `modules/agent_management/`（快照、仓储、服务、路由）；`channel_mapping` 的更新端点增加绑定字段。
- **接口**：新增 Agent 与版本端点（含 `GET /agents/{id}/versions`，事实源 §12.3 需同步补充）；`PATCH /channels/{id}` 请求体扩展。
- **数据**：新增 `agent` schema 两张表、`agent_versions` 不可变触发器、`channels.default_agent_id` 外键与两个权限点。
- **文档**：事实源 §19 M1、附录 B、§12.3、§20.9；`openspec/project.md` 模块边界。
- **前置依赖**：`0003`（租户/workspace/RBAC）、`0005`（`channels.default_agent_id` 列与渠道 API）。
- **后续依赖**：`0007` 以 `agent_version_id` 作为运行输入；`0008`/`0011`/`0012` 填充快照中的知识、工具、身份引用；`0017` 在发布前加入评测门禁。

## Out of Scope

- **不做控制台页面**：延续 `0003`–`0005` 的做法，`agents` 模块保持占位，只交付 API 与测试。
- **不做 AC-AGENT-03/04（自治行为与并发）**：属 `0007` / `0014`，本变更只固化 `autonomy` 配置字段。
- **不做评测门禁（§11.5）**：发布只校验快照完整性；分数门禁与报告随 `0017-evaluation-and-gates` 接入。
- **不做知识库/工具/身份/模型的实体配置**：快照中这些字段可空，等 `0008`/`0011`/`0012`/`0010` 落地后由各自变更校验。
- **不做 Chatwoot Agent Bot 的创建与 Inbox 绑定**：`0001` 结论把发送身份留给绑定环节，但 AI 在 `A0` 阶段不发送；等 `0014` 需要真正发送时再单独立项。
- **不做 Agent 删除**：只提供 `status = archived`，避免运行中的历史 Run 失去引用。
