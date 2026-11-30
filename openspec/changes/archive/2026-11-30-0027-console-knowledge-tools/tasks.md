# Tasks

## 1. 客户端基础

- [x] 1.1 扩展 `ApiClient` 支持 `postForm`（FormData 不设置 JSON Content-Type）；补充客户端测试。验证：multipart 请求头与 body 正确。
- [x] 1.2 在 `app/routes.tsx` 用真实页面替换 `/knowledge`、`/tools` 占位路由，保留权限守卫。验证：路由测试覆盖有权限/无权限/未登录。

## 2. 知识库

- [x] 2.1 新增知识库 API 与 hooks：KB 列表/创建、文档列表/摄取、文档版本、发布。验证：MSW 覆盖成功、404、403 与 mutation 失效。
- [x] 2.2 实现知识库页面：工作空间选择、KB 列表与创建、空态/错误态。验证：列表、创建、重名 409 测试通过。
- [x] 2.3 实现文档列表与摄取：文件上传（FormData）与 URL 摄取。验证：两种方式成功、`PARAM_INVALID` 错误测试通过。
- [x] 2.4 实现文档版本行内展开：版本列表、空态、错误态。验证：展开后显示版本号与状态。
- [x] 2.5 实现发布知识库：确认对话框、成功显示版本号与时间、取消不发请求。验证：发布与取消测试通过。

## 3. 工具

- [x] 3.1 新增工具 API 与 hooks：工具列表/创建、创建版本、测试、凭证列表/创建/吊销。验证：MSW 覆盖成功、404、403 与 mutation 失效。
- [x] 3.2 实现工具列表与创建：名称、状态、描述。验证：列表、创建、重名 409 测试通过。
- [x] 3.3 实现工具版本表单：method、url_template、request/response Schema（JSON 文本域）、response_fields、risk_level、identity_level、ownership_required、timeout_ms。验证：合法提交成功，非法 JSON 在提交前显示字段错误。
- [x] 3.4 实现工具测试表单：params JSON 与 business_action_ref；`TIMEOUT_UNKNOWN` 提示结果未知且不自动重试。验证：成功与未知结果测试通过。
- [x] 3.5 实现凭证列表、创建与吊销：列表只显示掩码，创建不展示明文，吊销需确认。验证：三种操作测试通过。

## 4. 权限与验收

- [x] 4.1 按 `knowledge:manage`、`tool:manage` 控制创建/上传/发布/测试/凭证入口；只读角色不显示写操作。验证：角色可见性测试通过。
- [x] 4.2 断言后端 403 显示错误且不显示成功状态。验证：页面测试覆盖。
- [x] 4.3 新增 Playwright：登录 → 知识库（上传/发布）→ 工具（创建/测试）。验证：`pnpm --filter web-console e2e` 通过。
- [x] 4.4 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`。验证：全部通过，既有 E2E 不回归。
- [x] 4.5 更新事实源 §19 控制台页面说明与 §20.4 变更清单。验证：文档与 change 名一致，`openspec validate --strict` 通过。

## Workflow follow-up

- 归档后把新增需求合并到 `web-console` 主规格。
- 工具版本历史与执行记录待后端端点补齐后另立变更。
