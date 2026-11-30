# Tasks

## 1. 共享基础

- [x] 1.1 新增 `WorkspacePicker`：平台管理员选择租户后选择工作空间，租户管理员选择本租户工作空间；未选择时不请求。验证：三种分支组件测试通过。
- [x] 1.2 在 `app/routes.tsx` 用真实页面替换 `/channels`、`/agents`，并新增 `/agents/:agentId` 子路由，保留权限守卫。验证：路由测试覆盖有权限/无权限/未登录。

## 2. 渠道

- [x] 2.1 新增渠道 API 与 hooks：列表、创建、更新。验证：MSW 覆盖成功、404、403 与 mutation 失效。
- [x] 2.2 实现渠道页面：映射状态卡片、渠道列表、空态/错误态。验证：有映射/无映射/空列表/错误四种测试通过。
- [x] 2.3 实现创建渠道表单：register（account id + inbox id）与 provision（inbox 名称）。验证：两种模式成功、503 依赖错误、`PARAM_INVALID` 字段映射。
- [x] 2.4 实现渠道行内编辑：显示名、启用/停用。验证：保存后列表更新，失败保留输入。
- [x] 2.5 实现默认 Agent 绑定：下拉只列出同工作空间已发布 Agent，支持解绑。验证：绑定、解绑、非法 Agent 错误测试通过。

## 3. Agent

- [x] 3.1 新增 Agent API 与 hooks：列表、创建、详情、更新、版本列表、创建版本、发布、回滚。验证：MSW 覆盖成功、404、403 与 mutation 失效。
- [x] 3.2 实现 Agent 列表：名称、状态、当前版本，支持创建 Agent。验证：列表、创建、重名 409 测试通过。
- [x] 3.3 实现 Agent 详情与草稿表单：instructions、sop、model（provider/name/temperature/max_tokens）、autonomy、handoff_policy。验证：加载、保存、`PARAM_INVALID` 字段映射测试通过。
- [x] 3.4 实现归档/恢复 Agent 状态（`status=archived/active`）。验证：状态切换后列表显示最新状态。
- [x] 3.5 实现版本历史：创建版本、展示版本号与生效标记。验证：创建版本后出现新版本，无指令时显示错误。
- [x] 3.6 实现发布与回滚：确认对话框、调用接口、刷新版本历史。验证：取消不发请求，确认后生效版本更新。

## 4. 权限与验收

- [x] 4.1 按 `channel:manage`、`agent:manage` 控制创建/编辑/发布入口；只读角色不显示写操作。验证：各角色可见性测试通过。
- [x] 4.2 断言后端 403 显示错误且不显示成功状态。验证：页面测试覆盖。
- [x] 4.3 新增 Playwright：登录 → 渠道（登记/编辑）→ Agent（创建/编辑/发布）。验证：`pnpm --filter web-console e2e` 通过。
- [x] 4.4 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`。验证：全部通过，既有 E2E 不回归。
- [x] 4.5 更新事实源 §19 控制台页面说明与 §20.4 变更清单。验证：文档与 change 名一致，`openspec validate --strict` 通过。

## Workflow follow-up

- 先归档 `0025-console-foundation`，再归档本变更，确保 `web-console` 主规格按顺序合并。
- 后续补齐 Agent 知识库/工具绑定契约与页面，另立变更。
