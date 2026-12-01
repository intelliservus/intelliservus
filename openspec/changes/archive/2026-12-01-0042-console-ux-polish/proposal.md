# Proposal

## Why

当前控制台功能齐全，但页面节奏不清：租户/工作空间范围只表现为两个下拉框，导航 14 项且术语与 Chatwoot 冲突，工作台是等权卡片墙，时间和空态不够专业。AI 运营和客服主管打开后，很难在 10 秒内回答“我在哪、今天要处理什么、下一步做什么”。

## What Changes

- 范围上下文：header 改为面包屑式“租户 > 工作空间”范围控件，页面头部重复当前范围，切换时给出加载反馈。
- 导航：为模块增加图标与 tooltip；隐藏未交付的「评测」「运营」入口；「Agent」改名为「AI 智能体」，「协作」改为「AI 待办」，「渠道」改为「Chatwoot 接入」。
- 工作台：改为「今日待办 → AI 运行概览 → 资源」三层结构；最近运行改为紧凑表格；移除与导航重复的快捷入口。
- 时间与空态：统一 `zh-CN` 时间与相对时间；列表/队列空态提供下一步主操作。
- 文案术语：技术 ID、Trace、token 等只在详情页出现，列表使用业务语言。
- **BREAKING**：无。URL 查询参数与既有路由保持兼容。

## Capabilities

### New Capabilities

（无）

### Modified Capabilities

- `web-console`：修改「全局范围上下文」「工作台概览」，新增「导航可辨识性与术语」「时间呈现与空态」要求。

## Impact

- `apps/web-console/src/app/`：`layout.tsx`、`modules.ts`、`scope-switcher.tsx`、`page-header.tsx`。
- `features/overview/`、`features/queues/`、`features/runs/` 以及各列表页的空态/时间格式。
- 不改后端接口与 API 合约；不改变权限模型。
