# Tasks

## 1. 设置扩展

- [ ] 1.1 扩展 SettingsForm：7 天工作时间段增删、`HH:MM` 校验、按天提交 `weekly_hours`。验证：增删、非法时间测试通过。
- [ ] 1.2 增加节假日日期列表增删并提交 `holidays`。验证：添加/删除保存测试通过。
- [ ] 1.3 增加 `chatwoot_team_id` / `chatwoot_assignee_id` 输入并保存。验证：保存与清空测试通过。

## 2. 手动接管

- [ ] 2.1 新增手动接管表单：会话 ID、原因、提交 `POST /conversations/{id}/handoff`。验证：成功刷新接管列表、404/409 错误测试通过。
- [ ] 2.2 按 `handoff:manage` 控制设置与手动接管写操作。验证：只读用户测试通过。

## 3. 验收

- [ ] 3.1 新增 Playwright：登录 → 编辑工作时间 → 手动接管。验证：`pnpm --filter web-console e2e` 通过。
- [ ] 3.2 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`。验证：全部通过。
- [ ] 3.3 更新事实源 §19 控制台说明与 §20.4 变更清单。验证：`openspec validate --strict` 通过。

## Workflow follow-up

- 归档后把新增需求合并到 `web-console` 主规格。
