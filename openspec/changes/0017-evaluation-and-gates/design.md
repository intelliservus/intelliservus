# Design: 评测与发布门禁

## Context

事实源 §11 定义了 EvalSet/EvalCase/EvalRun/EvalResult、≥120 条 P0 覆盖、确定性检查优先、LLM 评审控制、五维评分与发布门禁。现有 `model_gateway` 已支持 Anthropic/OpenAI 兼容调用并写 `analytics.usage_ledger`，`agent_runtime` 可产出 Run、引用与工具摘要，但没有任何评测数据模型或执行器。

ADR-010 需要先决定：评测框架、评审模型、数据集与报告的事实源、CI 与发布门禁的衔接方式。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 执行框架 | 外部件平台 / 仓库内 Python 执行器 | **仓库内 Python 执行器** | 与 Runtime、模型网关、数据库同栈；CI 可重复；避免外部平台成为发布单点 |
| 数据集事实源 | 仓库 JSONL / 数据库 / 外部平台 | **仓库 JSONL + `evaluation` 表快照** | 可评审、可版本化、可 checksum；数据库保存运行快照 |
| 评审模型 | 固定单一模型 / 按环境配置 | **按 `EVAL_JUDGE_MODEL` 显式配置并写入 EvalRun** | 评审模型与版本必须可追溯；缺失时门禁失败而非静默降级 |
| 评分顺序 | LLM 全量打分 / 确定性检查优先 | **确定性检查优先，LLM 评审补充** | 工具、参数、转人工、拒答、引用可确定性判定；LLM 只评文本质量 |
| 报告事实源 | 外部平台 / PostgreSQL + JSON 报告 | **PostgreSQL 为事实源，JSON 报告为导出** | 与 AgentVersion 快照永久关联；外部平台可后续导出 |

## Interfaces

- `evaluation.run_eval(agent_version_id, eval_set_id, model_config) -> eval_run_id`
- 确定性检查复用 Runtime 的 Mock 工具、Mock 出站与固定知识快照。
- LLM 评审通过 `model_gateway` 调用，temperature 0，输入参考答案、rubric 与待评文本。
- 门禁读取 `eval_runs` 汇总与 `eval_results` 明细，输出通过/阻断。

## Failure Modes

- 评审模型不可用：门禁失败（不降级为规则打分）。
- 用例执行失败：计入失败，不跳过。
- 报告与版本快照不一致：门禁失败。
- 评测集 checksum 变化：拒绝复用旧 EvalRun。

## Security Considerations

- 评测在沙箱执行，工具与出站全部 Mock，禁止真实副作用。
- 用例中的敏感信息只存引用；报告不输出完整消息体与凭证。
- `blocker` 安全用例失败无条件阻断发布，不允许人工豁免。

## Alternatives Considered

- Langfuse 作为事实源：可观测细节丰富，但外部依赖进入发布路径，且与 §13.1「业务审计不依赖 Langfuse」冲突。
- 纯规则评分：无法评估 groundedness 与语气，无法满足 §11.4。
- 无参考答案开放式打分：评审不稳定，无法校准 κ。

## Rollout / Rollback

- 先落数据模型与执行器，再接入门禁；门禁默认报告模式，M5 退出前切为阻断。
- 回滚：关闭门禁开关即回到仅报告；已产生的 EvalRun 保留。
