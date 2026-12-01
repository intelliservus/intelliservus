# Proposal

## Why

运行页仍是“粘贴 Run ID 查询”，页面还写着“后端暂未提供 Run 列表”，但 `0032` 已经交付列表端点。工作台则展示实体数量（渠道、Agent、知识库、工具），不能回答客服主管“今天有什么需要处理”。

## What Changes

- 运行页默认展示当前工作空间的 Run 列表，支持状态过滤、cursor 分页与从列表进入详情。
- Run 列表展示状态、Agent、会话、开始时间、耗时与 token 用量；状态使用语义化中文标签。
- Run 详情保留 Trace、取消与直接 ID 查询。
- 工作台改为“待办优先”：待接管、待确认草稿、待审批工具、离线留言、失败 Run 与最近运行；实体数量降为次级信息。
- 待办项直接跳转到待办中心或对应详情，不再要求用户记忆 UUID。
- **BREAKING**：无。直接访问 `/runs/:runId` 仍可用。

## Capabilities

### New Capabilities

（无）

### Modified Capabilities

- `web-console`：新增「Run 列表与筛选」，修改「Run 查询与详情」与「工作台概览」。

## Impact

- `apps/web-console`：`runs-page`、`run-detail-page`、`overview-page`、导航与 E2E。
- 依赖 `0032` 的 Run 列表端点与 `0038` 的草稿列表端点；不新增后端接口。
- 依赖 `0037` 的全局工作空间范围。
