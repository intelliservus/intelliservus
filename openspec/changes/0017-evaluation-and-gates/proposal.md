# Change: 评测与发布门禁

## Why

M4 退出标准要求 ADR-010「评测框架与评审模型」有结论，M5 要求建立 ≥120 条评测集、按 §11.4 评分并按 §11.5 做发布门禁。当前仓库没有任何评测数据模型、执行器或评审实现，ADR-010 也尚未落文件。本变更先关闭 ADR-010，再按结论交付评测框架与门禁；剩余任务在 M5 内完成。

## What Changes

- 记录 ADR-010：评测框架、评审模型、评分与门禁方式。
- 建立 `evaluation` 数据模型：`eval_sets`、`eval_cases`、`eval_runs`、`eval_results`。
- 提供确定性评测执行器与 LLM 评审，按 §11.4 维度汇总。
- 提供发布门禁命令与报告，`blocker` 安全用例 100% 通过才放行。
- 建立 ≥120 条 P0 评测集并纳入 CI。

## Impact

- 受影响能力：`evaluation`
- 受影响数据：新增 `evaluation` schema 与迁移
- 受影响接口：`GET/POST /agents/{id}/eval-sets`、`POST /eval-sets/{id}/runs`、`GET /eval-runs/{id}`
- 前置依赖：`0007`、`0009`、`0011`、`0014`（Run、检索、工具、自治）
- 后续依赖：`0021`（安全用例清单）

## Out of Scope

- 外部评测平台（Langfuse/Promptfoo 等）作为事实源：ADR-010 记录为导出目标，不作为执行与门禁依赖。
- 线上质检的完整运营流程：只建立记录与回写入口，看板属于 `0020`。
- 自动生成用例：生成结果必须人工确认后才能进入 `blocker`/`major`。

## Acceptance

- ADR-010 状态为已定，事实源 §18、§19 M4 回写。
- M5 退出标准逐项通过（评测集 ≥120、blocker 100%、门禁演示、报告关联、质检闭环）。
