# Tasks

## 1. API 与路由

- [x] 1.1 新增身份 API 与 hooks：配置读取/保存、链接列表、吊销。验证：MSW 覆盖成功、403、404、503 与 mutation 失效。
- [x] 1.2 在 `app/modules.ts` 注册 `identity` 模块与导航，新增 `/identity` 路由并保留 `identity:read` 守卫。验证：路由与导航测试通过。

## 2. 页面

- [x] 2.1 实现身份页面骨架：`WorkspacePicker`、加载/空/错误状态。验证：未选工作空间不请求，选择后加载配置与链接。
- [x] 2.2 实现 issuer 表格：展示、添加行、删除行、整体保存。验证：新增/删除保存测试通过，非法 URL 显示错误。
- [x] 2.3 实现 Widget 密钥状态与写入：每渠道显示已配置/未配置，填写后随保存提交，未填写不提交。验证：状态、写入、空值省略、503 测试通过。
- [x] 2.4 实现身份链接列表与吊销确认。验证：列表、空态、吊销、取消测试通过。

## 3. 权限与验收

- [x] 3.1 按 `identity:manage` 控制保存与吊销入口；只读角色不显示写操作。验证：权限测试通过。
- [x] 3.2 新增 Playwright：登录 → 身份配置保存 → 身份链接吊销。验证：`pnpm --filter web-console e2e` 通过。
- [x] 3.3 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`。验证：全部通过。
- [x] 3.4 更新事实源 §19 控制台页面说明与 §20.4 变更清单。验证：文档与 change 名一致，`openspec validate --strict` 通过。

## Workflow follow-up

- 归档后把新增需求合并到 `web-console` 主规格。
- T3 与运行时验证交互待会话级页面方案确定后另立变更。
