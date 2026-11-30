# Design: 安全与压测

## Context

§16.3 定义了 8 类安全用例及最小条数；§16.4 要求安全用例进入发布门禁。现有测试分散在 `test_ingress`、`test_identity_*`、`test_tooling_*`、`test_outbound_*`、`test_isolation`、`test_rls`、`test_knowledge_*`、`test_runtime_context` 等文件，没有统一清单，无法回答「到底有多少条、覆盖哪些类别、是否都在 CI 跑」。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 清单格式 | Markdown 表格 / JSON / YAML | **JSON** | 标准库可直接解析；无需新增依赖；便于机器校验 |
| 清单位置 | `docs/` / `tests/security/` | **`tests/security/`** | 与测试同仓同生命周期；CI 直接执行 |
| 与测试的关联 | 复制用例 / 引用测试函数 | **引用文件与函数名** | 避免重复实现；校验函数存在性即可发现脱节 |
| CI 接入 | 独立脚本 / pytest 测试 | **pytest 测试** | 现有 CI 已跑 `uv run pytest`，无需新增流水线步骤 |
| 注入防护 | 仅提示词约束 / 内容转义 | **块标签转义** | 闭合标签可提前结束数据块，必须做结构层防护 |

## Interfaces

`tests/security/security-cases.json`：

```json
{
  "version": 1,
  "required_total": 30,
  "categories": { "cross_tenant": { "min": 8, "label": "..." } },
  "cases": [
    {
      "id": "SEC-TEN-01",
      "category": "cross_tenant",
      "severity": "blocker",
      "description": "...",
      "file": "tests/test_isolation.py",
      "test": "test_reads_across_tenant_and_workspace_are_denied"
    }
  ]
}
```

`tests/security/test_security_registry.py` 校验总条数、类别下限、ID 唯一、严重级别与函数存在性。

## Failure Modes

- 清单条数或类别不足：CI 失败。
- 引用的测试函数被重命名或删除：CI 失败。
- 新增安全测试未登记：不阻断，但清单覆盖率下降；由评审检查。

## Security Considerations

- 不可信内容（客户消息、工具结果、知识片段）中的 `<customer_messages>`、`<tool_results>`、`<knowledge_sources>` 开闭标签统一转义，防止闭合标签逃逸。
- 清单只记录测试引用与描述，不包含凭证或真实数据。

## Alternatives Considered

- Markdown 清单：人读友好，但无法可靠校验，容易与测试脱节。
- 每条安全用例重写为独立测试：重复实现，维护成本高。

## Rollout / Rollback

- 清单与校验测试独立，不改变业务接口；回滚仅删除清单与校验测试。
- 注入转义属于运行时行为修正，回滚需同时回退对应测试。
