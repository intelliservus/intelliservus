# Tasks

## 1. 索引与检索服务

- [x] 1.1 新增迁移 `0014-retrieval-indexes.sql`：启用 `pg_trgm`、建 HNSW 与 GIN trgm 索引、给 `agent.agent_runs` 增加 `citations` / `retrieval` 两列；验证：迁移幂等，空库与小数据量下索引可用
- [x] 1.2 实现 `modules/knowledge/retrieval.py`：按知识库版本取文档版本集合、向量 top-40、关键词 top-40、RRF(k=60)、top-8、阈值 0.35 与引用结构；验证：构造数据下融合顺序与阈值行为正确
- [x] 1.3 检索单测：文档版本过滤、跨租户为空、仅关键词命中、无依据返回空；验证：`uv run pytest tests/test_knowledge_retrieval.py` 通过

## 2. 绑定与运行时集成

- [x] 2.1 在 `AgentService.create_version` 校验 `knowledge_base_version_id`：存在、同 Workspace、已发布；为空则跳过；验证：四种情况各有用例
- [x] 2.2 运行时集成：`AgentRunService` 在绑定知识库时调用检索，`context` 增加受 4,000 token 预算约束的检索块，引用与检索摘要写入 Run；验证：有/无绑定、有/无依据的 Run 行为
- [x] 2.3 `GET /agent-runs/{id}` 返回 `citations` 与检索摘要，扩展 OpenAPI 并生成类型；验证：引用含文档版本与 chunk 标识并可回溯（AC-KB-02）

## 3. 验证与性能

- [x] 3.1 隔离与引用集成测试：两租户两工作空间下检索互不可见，引用能定位到 `document_versions` 与 `chunks`；验证：AC-KB-04 与 AC-KB-02 的用例通过
- [x] 3.2 新增压测脚本 `scripts/bench_retrieval.py`：生成 200k chunk 并输出 P50/P90/P95/P99，本地运行并记录结果；验证：脚本可重复执行，P95 数据写入变更说明

## 4. 文档

- [x] 4.1 回写文档：事实源 §19 M2 勾选「检索隔离与性能达标」、§8.3 标注实现方式、§12.4 说明检索为进程内调用、§20.9 完成记录；`openspec/project.md` 补充检索配置；验证：`openspec validate 0009-knowledge-retrieval --strict` 通过

## Workflow follow-up

- 全部任务完成并通过评审后归档变更，合并 `knowledge` / `agent-management` / `agent-runtime` 增量到 `openspec/specs/`。
- 归档前确认 `0010-model-gateway` 的 proposal 已引用 `EmbeddingClient` 与检索阈值校准需求。
