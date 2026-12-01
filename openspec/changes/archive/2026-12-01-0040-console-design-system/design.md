# Design

## Context

- 当前 `index.css` 是 shadcn 默认灰阶令牌；页面标题 20px、正文 13–14px。
- 状态以字符串直接渲染，颜色只有默认/`secondary`/`outline`/`destructive`。
- `DataTable` 只有 core row model 与骨架占位。
- `0037` 会先落地导航分组与范围上下文。

## Goals / Non-Goals

**Goals:**

- 建立一套“调度台”气质的视觉系统：冷静、紧凑、以状态和队列为中心。
- 状态在任何页面都能被快速识别，同时满足可访问性。

**Non-Goals:**

- 不引入新的 UI 框架或图标库。
- 不做深色模式专项优化（沿用现有变量结构）。
- 不改变业务行为与 API。

## Decisions

### 颜色

| 令牌 | 值 | 用途 |
|---|---|---|
| `--paper` | `#F6F7F9` | 应用底色 |
| `--surface` | `#FFFFFF` | 表格与面板 |
| `--ink` | `#101828` | 主文本 |
| `--muted-ink` | `#667085` | 辅助文本 |
| `--line` | `#E4E7EC` | 分隔线与边框 |
| `--accent` | `#0F766E` | 运营主色、选中态 |
| `--attention` | `#B54708` | 待办、风险 R2 |
| `--danger` | `#B42318` | 失败、拒绝、R3 |
| `--success` | `#067647` | 成功、已发布 |
| `--info` | `#175CD3` | 运行中、R1 |

风险映射：R0 中性、R1 info、R2 attention、R3 danger。Run：queued 中性、running info、succeeded success、failed danger、cancelled 中性、superseded 中性偏紫灰。审计 allow 中性、deny danger。所有状态同时显示中文文本，颜色不是唯一信息。

### 字体

- UI：`"IBM Plex Sans", "Noto Sans SC", sans-serif`；ID/代码：`"IBM Plex Mono"`。
- 层级：页面标题 24px/600，区块标题 16px/600，正文 14px/400，辅助 12px/400；指标使用 `font-variant-numeric: tabular-nums`。
- 行高：标题 1.25，正文 1.6；正文最大行宽约 72 字符。

### 布局

```text
+--------+------------------------------------------+
| 216px  | 48px 范围栏                               |
| 侧栏   +------------------------------------------+
| 可折叠 | 页面头部：面包屑 / 标题 / 主操作           |
|        +------------------------------------------+
|        | 内容：8pt 网格，边框分隔，少用阴影         |
+--------+------------------------------------------+
```

- 圆角 6px；卡片只用于离散对象或队列分组；区块之间用标题与间距，不用每块都套卡片。
- 表格行高 36px，表头吸顶；移动端表格允许横向滚动但页面本身不滚动。
- 动效只用于抽屉/对话框打开与状态变化；尊重 `prefers-reduced-motion`。

### 组件清单

- `StatusBadge`（状态域 + 值 + 中文标签 + 语义色）。
- `RiskBadge`、`RunStateBadge`、`DecisionBadge`。
- `PageHeader`、`SectionHeader`（标题 + 数量 + 操作）。
- `DataTable` 增加密度、骨架行、空态操作、吸顶。
- `EmptyState` / `ErrorState` 带下一步操作。

## Risks / Trade-offs

- **范围较大**：按页面分批替换，先共享组件再逐页接入。
- **字体加载**：中文回退到系统字体，避免阻塞首屏。
- **颜色对比**：主色与语义色需用实际背景验证 AA；状态不只靠颜色。
