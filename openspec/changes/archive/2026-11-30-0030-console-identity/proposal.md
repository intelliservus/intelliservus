# Proposal

## Why

M3 的客户身份能力（T0–T3、企业 ES256+JWKS、Widget HMAC、身份链接）只有 API，没有控制台页面。管理员无法在页面配置企业 issuer、查看/轮换 Widget 密钥状态或吊销身份链接，只能通过 API 验证。

## What Changes

- 身份页面（按工作空间）：使用共享工作空间选择器。
- 身份配置：
  - 查看与编辑企业 issuer 列表（issuer、JWKS URL、算法 ES256）。
  - 查看各渠道 Widget 密钥的配置状态；为指定渠道写入/轮换密钥（密钥只写不回显）。
- 身份链接：列表展示联系人、来源（widget_hmac / enterprise_sso / otp）、等级相关字段、状态与过期时间；支持吊销（二次确认）。
- 权限感知：`identity:read/manage`。

## Capabilities

### New Capabilities

（无。）

### Modified Capabilities

- `web-console`: 增加客户身份配置与身份链接管理页面。

## Impact

- 代码：`apps/web-console/src/features/identity/`，复用 `WorkspacePicker`、页面状态、确认对话框与表单封装。
- 接口：消费既有 `GET/PUT /workspaces/{id}/identity-config`、`GET /workspaces/{id}/identity-links`、`DELETE /workspaces/{id}/identity-links/{linkId}`；修正 OpenAPI 中 `IdentityConfigRequest.issuers` 的写入字段为后端要求的 `jwks_url`。
- 数据：无后端变更。

## Out of Scope

- `POST /identity/widget/verify`、`POST /identity/enterprise/verify`、`POST /identity/enterprise/revoke`：运行时/SDK/外部业务系统调用，不属于管理员配置页面。
- `POST /identity/t3/challenge`、`POST /identity/t3/verify`：会话级二次认证，属于运行时交互，另行安排。
- 身份链接创建（运行时验证产生）。
- 密钥明文展示或导出；页面只显示“已配置/未配置”。

## Acceptance

- 平台/租户管理员可选择工作空间，查看身份配置与身份链接。
- 可新增/删除 issuer 并保存；JWKS URL 非法时显示错误。
- 可为渠道写入 Widget 密钥，保存后状态显示“已配置”，页面不显示明文。
- 可吊销身份链接，需二次确认；吊销后列表状态更新。
- 无 `identity:manage` 不显示写操作；后端 403 显示为错误。
- Playwright 覆盖「登录 → 身份配置保存」与「身份链接吊销」主路径。
