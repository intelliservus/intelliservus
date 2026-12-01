# Proposal

## Why

控制台目前使用 shadcn 默认纯灰阶令牌、统一的卡片和 20px 页面标题，所有状态几乎都是同一种灰色 Badge。结果不同页面看起来完全一样，风险等级、Run 状态、审计决定无法一眼区分，表格密度和移动端也不适合长时间运营工作。

## What Changes

- 建立控制台设计令牌：冷中性底色、单一运营主色、注意/危险/成功/信息语义色。
- 统一状态呈现：Run 状态、R0–R3 风险、审计 allow/deny、文档/工具/渠道状态使用中文标签与语义色。
- 统一字体层级与数字排版：页面标题、区块标题、正文、辅助文本与 tabular numerals。
- 升级表格：紧凑行高、吸顶表头、骨架行、内联筛选与空态操作。
- 统一空态与错误态：说明发生了什么、下一步能做什么。
- 壳层响应式：侧栏可折叠，窄屏可用；键盘焦点可见，尊重减少动效。
- **BREAKING**：无。仅视觉与呈现层调整，不改变 API 或权限。

## Capabilities

### New Capabilities

（无）

### Modified Capabilities

- `web-console`：新增「语义状态呈现」「响应式与可访问性」，修改「列表与错误状态」。

## Impact

- `apps/web-console/src/index.css`：设计令牌与全局排版。
- `components/ui/*`、`components/data-table`、`components/feedback`、`app/layout.tsx`。
- 各业务页面替换硬编码颜色/状态文本。
- 依赖 `0037` 的导航结构；不改后端。
