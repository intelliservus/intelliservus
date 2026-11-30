# Design

## Context

- 身份 API：`GET/PUT /workspaces/{id}/identity-config`、`GET /workspaces/{id}/identity-links`、`DELETE /workspaces/{id}/identity-links/{linkId}`。
- `GET` 配置返回 `issuers` 与 `widgetSecrets`（每个渠道只返回 `configured` 布尔值，不返回密钥）。
- `PUT` 配置为整体替换语义：issuer 列表中未出现的既有 issuer 会被停用；`widget_secrets` 只做 upsert，不能通过该接口删除。
- 契约注：读取 issuer 返回 `jwksUrl`，写入请求使用 `jwks_url`；OpenAPI 已为请求单独定义 `IssuerConfigRequest`。
- 验证类端点（Widget/Enterprise verify、T3 challenge/verify、Enterprise revoke）属于运行时/SDK/外部系统，不在管理员页面。

## Goals / Non-Goals

**Goals:**

- 管理员可在页面配置 issuer、写入/轮换 Widget 密钥、查看并吊销身份链接。
- 复用 `WorkspacePicker`、页面状态、确认对话框与表单模式。

**Non-Goals:**

- 运行时验证、T3 二次认证、Enterprise revoke。
- 客户身份实体列表（无端点）。
- 密钥明文展示、导出、删除。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| issuer 编辑 | 即时保存 / 整体保存 | **表格行编辑 + 整体保存** | 后端 PUT 是替换语义；逐条保存会误停用其他 issuer |
| Widget 密钥 | 显示掩码 / 仅状态 | **仅状态 + 写入框** | GET 不返回密钥；只写不回显 |
| 空密钥处理 | 提交空值 / 省略 | **省略未填写的渠道** | 避免覆盖已有密钥；后端无删除语义 |
| 身份链接 | 单独详情页 / 列表行 | **列表 + 吊销确认** | 链接字段少；无需详情页 |
| 工作空间上下文 | 每页自选 / 复用 picker | **复用 `WorkspacePicker`** | 与渠道/Agent/知识库一致 |

## Interfaces

- `GET /workspaces/{id}/identity-config` → `{issuers, widgetSecrets}`
- `PUT /workspaces/{id}/identity-config` `{issuers, widget_secrets}`
- `GET /workspaces/{id}/identity-links` → `IdentityLink[]`
- `DELETE /workspaces/{id}/identity-links/{linkId}` → 204

## Failure Modes

- JWKS URL 非法：后端 400/`PARAM_INVALID`，页面显示错误并保留输入。
- 密钥存储不可用：503，页面显示依赖错误，不显示成功。
- 链接不存在或跨租户：404。
- 403：显示无权限错误。

## Risks / Trade-offs

- **PUT 替换 issuer** → 页面必须提交完整列表；删除行即停用。
- **密钥不可删除** → 页面不提供删除按钮，只提供设置/轮换。
- **无客户身份列表** → 只能通过身份链接间接查看。
- **长列表** → 身份链接可能较多；首版消费数组接口，后续再评估 cursor 分页。

## Migration Plan

- 无数据迁移；新增 `/identity` 路由与导航项。
- 回滚：移除路由与导航项。

## Open Questions

- 是否需要在身份链接页展示 customer identity 标识；当前端点只返回 `customerIdentityId`，可作为列展示。
