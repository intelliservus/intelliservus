# Tasks

## 1. 安全用例清单

- [x] 1.1 新增 `tests/security/security-cases.json`，按 §16.3 八类登记 ≥30 条 blocker 用例并引用实际测试函数。验证：清单总数与类别下限达标。
- [x] 1.2 新增 `tests/security/test_security_registry.py`：校验总条数、类别下限、ID 唯一、严重级别与函数存在性。验证：`uv run pytest tests/security` 通过。
- [x] 1.3 补充 Prompt Injection 用例：工具结果、知识片段、多轮、闭合标签逃逸与指令替换。验证：新增测试通过。
- [x] 1.4 修复数据块闭合标签逃逸：对不可信内容中的块标签转义。验证：闭合标签注入测试通过。

## 2. 文档与验收

- [x] 2.1 更新事实源 §16.3、§19 M3 与 spec 增量。验证：`openspec validate --strict` 通过。
- [ ] 2.2 在 CI 日志中保留安全用例清单校验结果。验证：流水线输出可见清单条数与类别统计。

## 3. 后续（M7）

- [ ] 3.1 压测脚本与报告（AC-PERF-02）。
- [ ] 3.2 安全测试报告归档与发布门禁接入。
