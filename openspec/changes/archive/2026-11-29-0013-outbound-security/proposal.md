# Proposal

## Why

§9.5 要求所有主动出站访问经同一组件，但当前有四个直连实现：`0011` 的过渡连接器、`0008` 的知识抓取守卫（DNS 校验与连接分离）、Chatwoot 客户端与模型供应商客户端（直接 httpx）。ADR-009 已定案采用进程内受控连接器与双档策略，AC-OSS-01 需要在本变更收口。

## What Changes

- 新增 `modules/outbound/`：从 `tooling` 迁出统一连接器，提供 `tenant`（租户可控 URL，仅公网 80/443）与 `platform`（管理员静态配置，允许私网/任意端口）两档。
- 强化地址校验：IDNA、拒绝 userinfo/fragment/zone id、整数与十六进制 IP 规范化、IPv4-mapped、`100.64/10` 与云元数据地址、混合解析视为 DNS 重绑定。
- 进程内限额：按 `(tenant_id, host)` 的并发信号量与 QPS 令牌桶，超限返回可重试错误并审计。
- 调用方迁移：知识抓取删除独立守卫、Chatwoot 客户端、模型/embedding 供应商、JWKS 全部改经统一连接器；robots.txt 与业务级大小/超时保留在原模块。
- 架构约束：新增测试禁止 `modules/outbound/` 之外实例化 httpx 客户端。
- 审计统一：所有尝试写 `audit.outbound_request_audits`，字段与 `0011` 一致并补充 profile 与 host。

## Capabilities

### New Capabilities

- `outbound-security`：统一出站入口、两档目标策略、DNS 绑定与重绑定防护、跳转与限额、审计与调用方约束。

### Modified Capabilities

（无。新增能力覆盖调用方必须遵守的出站约束；知识抓取、Chatwoot、模型网关的对外行为不变。）

## Impact

- **代码**：新增 `modules/outbound/`；`tooling`、`identity`、`knowledge`、`channel_mapping`、`model_gateway` 改为依赖该模块；删除 `knowledge/urls.py` 的抓取实现（保留 robots 解析）。
- **数据**：`audit.outbound_request_audits` 增加 `profile` 与 `target_host` 列（迁移）。
- **配置**：出站默认并发/QPS、最大响应体、超时；`platform` 档目标来自既有 Chatwoot/模型配置。
- **接口**：不新增公开端点；工具与知识 API 行为不变。
- **文档**：事实源 §8.5、§9.5、§16.2、§18 ADR-009、§19 M3 与 §20.9。
- **前置依赖**：`0011`（连接器与出站端口）、ADR-009（已定）。
- **后续依赖**：`0021` 接管分布式限流与安全用例门禁扩展。

## Out of Scope

- **不做出站代理 / sidecar**：ADR-009 保留为重新评估条件，本变更只实现进程内连接器。
- **不做分布式配额**：多副本按实例限额，全局配额与租户计费属于 `0021`。
- **不做流式（SSE）响应**：模型调用仍读取完整响应，流式属于后续变更。
- **不做 TLS 检查或内容防泄漏**：需要代理模式时再评估。
- **不做租户自定义私网白名单**：`platform` 档只服务管理员静态配置的目标。
