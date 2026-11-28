# Tasks

## 1. 数据与网关

- [x] 1.1 新增迁移 `0016-usage-ledger.sql`：建 `analytics` schema 与 `usage_ledger`（追加写触发器、RLS、`saas_app` 授权）；验证：迁移幂等，UPDATE/DELETE 被拒绝，跨租户不可见
- [x] 1.2 新增 `modules/model_gateway/` 骨架与配置：`MODEL_PROVIDER`、`MODEL_MAX_RETRIES`、`EMBEDDING_PROVIDER`、`MODEL_PRICING_JSON`；验证：配置解析与默认值有单测
- [x] 1.3 实现供应商适配器：Anthropic Messages、OpenAI 兼容 chat、OpenAI 兼容 embedding、本地 hash embedding；验证：两种 chat 与两种 embedding 的响应解析各有用例

## 2. 重试与记账

- [x] 2.1 实现有界重试与错误分类（超时/429/5xx 重试，其他 4xx 永久失败，无凭据不发请求）；验证：瞬时与永久错误各有用例，重试次数不超过上限
- [x] 2.2 实现用量记账：按模型单价计算成本，成功调用写 1–3 行，写入失败只告警；验证：chat 输入/输出、embedding、无单价配置三类用例

## 3. 集成与校准

- [x] 3.1 运行时改为依赖网关：chat 调用带 `agent_run_id`，Run 仍保存 token；验证：原有 Run 测试通过，用量记录归属正确
- [x] 3.2 知识模块改为经网关做 embedding（摄取与检索），带租户/工作空间；验证：摄取与检索测试通过，用量记录存在
- [x] 3.3 新增 `scripts/calibrate_threshold.py`：采样 top-1 相似度并输出分位数；验证：脚本可对已有知识库运行并输出结果

## 4. 验证与文档

- [x] 4.1 全量测试与集成：网关单测、用量记账、运行时与知识回归；验证：`uv run pytest` 全绿，ruff/mypy 通过
- [x] 4.2 回写文档：事实源 §2.2/§3.2（analytics）、§19 M2、附录 B、§20.9；`openspec/project.md` 补充网关配置；验证：`openspec validate 0010-model-gateway --strict` 通过

## Workflow follow-up

- 全部任务完成并通过评审后归档变更，合并 `model-gateway` / `agent-runtime` / `knowledge` 增量到 `openspec/specs/`。
- 归档前确认 `0020-analytics-and-cost` 的 proposal 已引用 `usage_ledger` 的字段与成本口径。
