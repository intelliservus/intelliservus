# Tasks

## 1. 数据与模块骨架

- [x] 1.1 编写 `0021-outbound-audit-columns.sql`：为 `audit.outbound_request_audits` 增加 `profile`（默认 `tenant`）与 `target_host`，并更新 `0017` 的 down/up 说明。验证：迁移可在本地应用/回滚，旧行有默认值。
- [x] 1.2 新增 `modules/outbound/`（`gateway.py`、`connector.py`、`addresses.py`、`limits.py`、`audit.py`），从 `tooling/outbound.py` 迁入连接器并删除旧文件；更新 `tooling` 与 `identity` 导入。验证：既有工具/JWKS 测试全部通过。

## 2. 地址、档位与限额

- [x] 2.1 实现双档解析与地址规范化：IDNA、userinfo/fragment/zone 拒绝、整数/十六进制 IP、IPv4-mapped、`100.64/10`、元数据；tenant 档混合解析报重绑定，platform 档允许私网但拒绝元数据/链路本地。验证：参数化单测覆盖全部地址类别与两档差异。
- [x] 2.2 实现进程内限额：`(tenant_id, host)` 并发信号量与 QPS 令牌桶、`OutboundLimited`、空闲清理与容量上限。验证：并发/速率超限快速失败，清理后 map 不增长。
- [x] 2.3 扩展审计写入：`profile`、`target_host`、跳转链、原因；写失败只告警。验证：允许与拦截各一条审计断言，字段正确。

## 3. 调用方迁移

- [x] 3.1 迁移知识抓取到统一端口，保留 robots.txt 与 `FetchedUrl` 契约，`url_transport` 转交连接器。验证：`test_knowledge_urls` 与摄取测试通过，不再直连 httpx。
- [x] 3.2 迁移 Chatwoot 客户端：绝对 URL、`platform` 档、错误映射不变、注入 transport 供测试。验证：`test_chatwoot_client` 与开通测试通过。
- [x] 3.3 迁移模型与 embedding 供应商：`platform` 档、超时/大小可配、`ModelUnavailable` 映射不变。验证：模型网关与供应商契约测试通过。
- [x] 3.4 迁移 JWKS 到 `tenant` 档并更新导入。验证：JWS 测试（缓存、轮换、不可达）通过。
- [x] 3.5 新增架构测试：除 `modules/outbound/` 外禁止实例化 httpx 客户端，并断言 `platform` 档只出现在白名单调用点。验证：测试通过，人为添加直连可被检出。

## 4. 安全用例与回归

- [x] 4.1 建立 AC-OSS-01 用例集（≥8）：回环/私网/链路本地/元数据/IPv6、整数与十六进制编码、跳转、混合解析、zone id、userinfo。验证：全部返回预期错误码并写审计。
- [x] 4.2 全量回归：`uv run ruff check .`、`uv run mypy`、`uv run pytest`、`pnpm lint`、`pnpm typecheck`、`pnpm test`。验证：命令全部通过；工具超时仍映射 `TOOL_TIMEOUT_UNKNOWN` 且不自动重试。

## 5. 文档

- [x] 5.1 更新事实源 §8.5、§9.5 实现注、§16.2 AC-OSS-01、§18 ADR-009、§19 M3 与 §20.9。验证：文档与实现一致，M3 的 SSRF 用例勾选有对应测试。

## Workflow follow-up

- 审阅完成后运行 `openspec-archive-change 0013-outbound-security` 并同步主 specs。
- 归档后按用户指示提交；未明确要求时不要执行 git 写操作。
