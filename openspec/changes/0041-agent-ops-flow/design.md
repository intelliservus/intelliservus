# Design

## Context

- Agent 详情已有草稿表单、绑定卡、版本表与发布/回滚 hooks。
- 创建版本需要先保存草稿；发布的是某个已存在版本，而不是草稿。
- 渠道绑定是发布后真正生效的前提，但可以在 Agent 发布后再绑定。
- `0040` 提供状态组件与页面头部；本 change 在其上组织流程。

## Goals / Non-Goals

**Goals:**

- 让 AI 运营在一个页面内看清“下一步做什么”，减少在卡片之间寻找操作。
- 把必填与可选检查分开，避免阻止合理的预发布流程。

**Non-Goals:**

- 不新增后端预检端点；不改变发布/回滚接口。
- 不实现会话测试或模型试跑（另立 change）。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 流程状态 | 后端返回 / 前端推导 | **前端推导** | 现有数据足够；避免新接口 |
| 必填项 | 全部检查 / 分级 | **必填阻塞，可选提示** | 知识库/工具并非所有 Agent 必需 |
| 版本操作 | 分散 / 流程条 | **流程条 + 版本表次级** | 主路径清晰 |
| 未保存保护 | 无 / 路由拦截 | **路由离开确认** | 防止丢失长指令 |

### 流程推导

```text
draftSaved = 最近保存成功且无 dirty
versionPending = 存在未生效版本
activeVersion = agent.activeVersionId
step = !draftSaved ? 草稿 : !ready ? 就绪检查 : !versionPending ? 创建版本 : 发布
```

### 就绪检查

| 检查 | 级别 | 数据来源 |
|---|---|---|
| 指令非空 | 必填 | agent.instructions |
| 模型名称/供应商 | 必填 | agent.model |
| 至少一个渠道绑定 | 必填 | channels.defaultAgentId |
| 知识库版本 | 可选 | agent.knowledgeBaseVersionId |
| 工具绑定 | 可选 | agent.toolVersionIds |
| 自治与接管设置 | 可选 | agent.autonomy / handoff_policy |

未满足的必填项显示修复链接（跳到草稿、模型或渠道）；可选未满足显示提示。发布仍以后端成功为准。

## Risks / Trade-offs

- **前端检查与后端不一致**：以后端错误为准，前端只做提示。
- **渠道绑定可能滞后**：允许先发布再绑定，检查项会提示“尚未绑定渠道”。
- **未保存拦截影响测试**：E2E 需覆盖确认对话框与取消路径。
