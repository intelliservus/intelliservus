# Design

## Context

- `0025`/`0026` 已建立 `WorkspacePicker`、页面状态、确认对话框、表单封装、TanStack Query hooks 与生成类型。
- 知识库 API：KB 列表/创建、文档列表/摄取（multipart）、文档版本、发布快照。
- 工具 API：工具列表/创建、创建版本、测试、凭证列表/创建/吊销；没有版本历史列表与执行记录列表。
- 上传端点要求 `multipart/form-data`，现有 `ApiClient` 只发送 JSON。

## Goals / Non-Goals

**Goals:**

- 从页面完成知识库摄取/发布与工具定义/测试/凭证管理。
- 复用现有页面模式，保持纯前端变更。
- 补齐客户端 FormData 支持。

**Non-Goals:**

- 工具版本历史与执行记录（后端无查询端点）。
- 知识库/文档删除、重新解析、批量上传。
- cursor 分页与实时摄取进度。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 文件上传 | JSON base64 / multipart | **multipart** | 与后端契约一致；避免大文件 base64 膨胀 |
| 页面结构 | 知识库与文档分成两个路由 / 单页主从 | **单页主从** | 知识库数量小；减少路由与上下文传递 |
| 文档版本 | 单独页面 / 行内展开 | **行内展开** | 版本列表短；随文档上下文展示 |
| 发布范围 | 选择版本 / 发布全部 ready | **发布全部 ready** | 后端支持省略 ids；首切片不做版本挑选 |
| 工具版本历史 | 等待后端端点 / 仅创建 | **仅创建** | 不伪造后端能力；Out of Scope 已记录 |
| 工具 Schema 输入 | 表单字段 / JSON 文本域 | **JSON 文本域 + 客户端解析** | Schema 结构自由；提交前校验 JSON |
| 凭证展示 | 明文 / 掩码 | **掩码** | 安全约束；创建响应也不展示明文 |

### 知识库页面

```text
/knowledge
  +-- WorkspacePicker
  +-- 知识库列表 + 创建
  +-- 选中知识库
        +-- 文档列表（名称/来源/状态/最新版本）
        +-- 上传文件 / URL 摄取
        +-- 文档版本行内展开
        +-- 发布快照（确认对话框）
```

### 工具页面

```text
/tools
  +-- WorkspacePicker
  +-- 工具列表 + 创建
  +-- 选中工具（详情卡片）
        +-- 创建版本（method/url/schemas/risk/identity/timeout）
        +-- 测试工具（params JSON / business_action_ref）
        +-- 凭证列表 + 创建 + 吊销
```

### 数据与状态

- 查询 key：`['knowledge-bases', workspaceId]`、`['knowledge-documents', kbId]`、`['document-versions', docId]`、`['tools', workspaceId]`、`['tool-credentials', toolId]`。
- 摄取/发布/创建版本/测试/凭证 mutation 后失效对应 key。
- 文件上传：`FormData` 携带 `file`；URL 摄取：`FormData` 携带 `url` 与可选 `name`。
- JSON Schema 与测试参数在提交前用 `JSON.parse` 校验；失败显示字段错误，不发请求。

## Risks / Trade-offs

- **没有工具版本历史** → 页面只展示创建结果；后端新增查询端点后补列表。
- **摄取是异步任务** → 列表状态由后端返回；本切片不做轮询/实时进度。
- **发布全部 ready 版本** → 用户不能挑选版本；后续可加版本选择。
- **大文件上传** → 依赖后端配额与单个文件限制；前端只做必填校验。

## Migration Plan

- 无数据迁移；用真实页面替换 `/knowledge`、`/tools` 占位路由。
- 回滚：恢复占位路由即可。

## Open Questions

- 无阻塞性问题；工具版本历史与执行记录待后端端点补齐。
