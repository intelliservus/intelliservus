# Design

## Context

`0011` 的 `RestrictedHttpConnector` 已在 `tooling/outbound.py` 实现单档（仅公网、80/443）连接器，`identity.jws` 与 `tooling` 依赖它；`knowledge/urls.py` 有自己的守卫但 DNS 校验与 httpx 连接分离；`channel_mapping/chatwoot.py` 与 `model_gateway/providers.py` 直接使用 httpx。ADR-009 决定采用进程内受控连接器与双档策略（平台配置端点允许私网/任意端口），并保留代理作为重新评估条件。

## Goals / Non-Goals

**Goals:**

- 一个组件覆盖全部出站调用，租户输入与平台配置各自适用明确档位。
- 地址规范化、DNS 绑定、跳转复验、限额与审计在所有调用方一致生效。
- 用自动化测试与架构约束防止绕过。

**Non-Goals:**

- 不实现 sidecar/egress proxy、分布式配额、SSE 流式代理、TLS 检查。
- 不为租户提供私网白名单或自定义档位。

## Decisions

### 1. 模块边界与 API

新增 `modules/outbound/`：

- `gateway.py`：`OutboundGateway` 协议、`OutboundRequest`/`OutboundResponse`、`OutboundBlocked`/`OutboundTimeout`/`OutboundLimited`。
- `connector.py`：`RestrictedHttpConnector`（从 `tooling/outbound.py` 迁入）。
- `addresses.py`：host 规范化与 IP 分类。
- `limits.py`：进程内并发与 QPS。
- `audit.py`：出站审计写入。

`OutboundRequest` 增加 `profile: Literal["tenant", "platform"]`、`max_redirects: int = 5`、`target_host` 由组件计算；`module` 必填。`tooling/outbound.py` 删除，`tooling`、`identity` 改为从新模块导入（不保留兼容 shim）。

### 2. 双档策略

- `tenant`：http/https、端口 80/443、仅公网；用于知识 URL、工具目标、JWKS。
- `platform`：http/https、任意端口、允许私网与回环；仍拒绝链路本地、组播、保留与元数据地址。仅管理员静态配置的 Chatwoot/模型 base URL 使用。
- 档位是调用点的常量参数，`OutboundRequest` 由代码构造，Pydantic DTO 不接受 profile 字段。

地址分类（`addresses.py`）：

```text
host 规范：IDNA encode、小写、去尾点；拒绝 userinfo/fragment/zone id/空标签
解析：getaddrinfo 一次 → IP 集合（IPv4-mapped 还原）
tenant：任一非公网 → 全拒；混合公网/私网 → OUTBOUND_DNS_REBIND_DETECTED
platform：过滤掉链路本地/元数据/保留/组播；剩余取第一个（允许私网/回环）
```

整数/十六进制/八进制 IP 依赖 `getaddrinfo` 归一化后再分类，避免自写解析遗漏。

### 3. 连接与跳转

- 连接地址使用已校验 IP（IPv6 加方括号），设置 `Host` 与 `sni_hostname` 扩展；`trust_env=False`，不使用环境代理。
- 手动处理跳转；每跳重新规范化与解析；跨 scheme 拒绝；303 与 301/302 的非 GET/HEAD 降级为 GET 并丢弃 body；`max_redirects` 上限 5。
- 流式读取并按 `max_bytes` 截断；超限抛 `OUTBOUND_SIZE_EXCEEDED`；超时抛 `OutboundTimeout`（保留 `TOOL_TIMEOUT_UNKNOWN` 语义由工具执行器映射）。

### 4. 限额

`limits.py` 维护 `dict[(tenant_id, host), Bucket]`：

- `asyncio.Semaphore` 限并发（默认 8）。
- 令牌桶限 QPS（默认 20，burst 20），`time.monotonic()` 补充令牌。
- 获取失败立即抛 `OutboundLimited(retry_after_ms)`，不排队；工具执行器映射为可重试错误，知识摄取按现有重试策略处理。
- 空闲 bucket 按最近使用时间清理，字典容量上限 10k，防止租户/域名组合导致内存增长。

### 5. 审计

`audit.outbound_request_audits` 增加 `profile text NOT NULL` 与 `target_host text`（迁移 `0021`）。每次尝试写入：profile、module、tenant/workspace、run/execution、脱敏 URL、host、解析 IP、跳转链、判定、状态、耗时、原因。写失败只告警（沿用 0011 行为）。

### 6. 调用方迁移

- **知识抓取**：`knowledge/urls.py` 的 `fetch_url` 保留为薄封装：robots.txt 解析保留（通过同一出站端口获取），正文抓取改为一次 `OutboundRequest(profile="tenant")`；返回 `FetchedUrl` 结构不变，导入解析器与任务代码不改。`url_transport` 注入改为传给 `RestrictedHttpConnector(transport=...)`。
- **Chatwoot**：`ChatwootClient` 不再持有 httpx 客户端；每个请求构造绝对 URL，`profile="platform"`，`max_bytes` 默认 10MB、超时 15s；`ChatwootError.kind` 映射保持（超时/传输/HTTP 状态）。
- **模型网关**：两个 chat provider 与 embedding provider 改用出站端口，`profile="platform"`；`max_bytes` 默认 10MB；错误映射保持 `ModelUnavailable`（超时/5xx 可重试，4xx 永久）。`transport` 参数改为传给连接器，测试用 `httpx.MockTransport` 不变。
- **JWKS**：`identity/jws.py` 改从 `modules/outbound` 导入，`profile="tenant"`（JWKS URL 由租户管理员配置）。
- **工具**：`tooling` 改从新模块导入；行为与错误码不变。

### 7. 架构约束

新增 `tests/test_outbound_architecture.py`：遍历 `src/saas_api` 的 `*.py`，除 `modules/outbound/` 外禁止出现 `httpx.AsyncClient(`、`httpx.Client(`、`httpx.stream(`；允许 `httpx.Headers`/`Response`/`MockTransport` 类型与测试代码。失败信息列出文件与行号。

替代方案：仅 code review 约定。否决——AC-OSS-01 要求统一入口可验证。

## Risks / Trade-offs

- **平台档允许私网** → 仅调用点常量选择，且 platform 档仍阻断元数据/链路本地；审查新增 platform 调用点作为架构约束的一部分（测试断言 platform 调用只出现在白名单文件）。
- **聊天/模型响应上限** → 默认 10MB，超过则显式失败；如真实 Provider 返回更大响应，需在调用点提高上限而不是关闭检查。
- **进程内限额多副本不共享** → 明确按实例限额；全局配额与分布式限流由 `0021` 处理。
- **DNS 解析阻塞事件循环** → 继续用 `asyncio.to_thread`；解析失败 fail-closed。
- **限流 map 内存增长** → 容量上限与空闲清理；测试覆盖清理逻辑。
- **连接器成为单点** → 纯进程内函数，无共享状态（除限流 map），故障只影响单次调用。

## Migration Plan

1. 应用 `0021` 迁移（审计列）；旧审计行 `profile` 默认 `tenant`、`target_host` 为空。
2. 先落地 `modules/outbound` 与测试，再逐个迁移调用方；每迁一个调用方跑其模块测试。
3. `tooling/outbound.py` 删除后同步更新所有导入；`identity` 与 `tooling` 的执行链回归必须全绿。
4. 回滚：恢复旧导入并回滚迁移；新旧连接器不并存（避免绕过）。
