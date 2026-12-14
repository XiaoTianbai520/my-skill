# DESIGN.md 输出模板

使用这份结构生成规范。令牌表沿用 Awesome Design MD 示例的 `version: alpha` 和语义令牌命名。下列值只是语法示例，按输入重新提取所有内容。可省掉确实没有意义的组件字段。无适用令牌时，用空映射保留该令牌组。

```yaml
---
version: alpha
name: Example-design-analysis
description: "一句话说明布局和最重要的视觉约束"
colors:
  canvas: "#F7F8F5"
  ink: "#212824"
  primary: "#255946"
  on-primary: "#FFFFFF"
typography:
  body:
    fontFamily: "system-ui, sans-serif"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: 0
rounded:
  sm: 8px
spacing:
  sm: 12px
  md: 16px
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "{spacing.sm} {spacing.md}"
    minHeight: 44px
---
```

```markdown
# <页面或产品> Design System

## Overview

写页面用途、内容层级和三条最有区分度的视觉原则。
写作用域和证据。列出路由或截图、已见区域、视口、主题或缩放信息。
写清每组令牌的证据类型，以及需要单独标注的条目。

## Colors

按用途说明关键颜色允许出现的区域及前景与背景搭配。
如有多个主题，列出主题条件和覆盖映射。

## Typography

写明主字体栈与回退。说明各字号层级对应的元素、字重、行高、字距和换行策略。

## Layout

写全局容器的宽度、边距、栅格和空间节奏。
用有序列表给出区域顺序。每个区域写父容器约束、子组件顺序、对齐、尺寸和层级。
描述合理的内容密度、溢出和图片的几何约束。

## Elevation & Depth

按从低到高顺序给出表面、边框、阴影或叠层的值、适用组件和触发条件。

## Shapes

将圆角和形状令牌映射到实际部件。图标形状影响识别时写尺寸、线宽和对齐。

## Components

按页面和复用优先级为关键组件设小节，并引用 YAML 中相同的命名。
依次注明用途、子项顺序和对齐、样式映射及尺寸约束、适用状态与可访问行为。
若存在焦点样式，写轮廓宽度、颜色和偏移。给需要切换的内容写触发方式和布局结果。

## Do's and Don'ts

写能实际判定的原则，例如主操作色的使用范围、次级行动的处理和外边距的归属。

## Responsive Behavior

使用表格或列表给出适用区间、边距、列数、区域顺序、导航和溢出结果。
标出源自观察或源码的规则，以及下游实现应采用的推荐规则。

## Iteration Guide

给下游 Agent 一个明确的实现顺序，包括令牌、页面骨架、组件、状态和响应式。
列出验收步骤。用确切的视口和预期结果检查区域顺序、宽度或列数、视觉辨识点和交互。

## Known Gaps

列出未能观察或证实、且会影响实现的条目及可直接采用的补全规则。
无相关缺口时写明本次证据覆盖范围。
```

## 提高交付可执行性

- `Measured` 示例。默认态主按钮的背景由 `getComputedStyle` 实测，并在 YAML 中定义为 `{colors.primary}`。正文说明只用于当前区域的主操作。
- `Estimated` 示例。截图中同类型卡片边界约有 10–14 图像像素的圆角。选 12px 作为实现值，放入 `rounded.card`，保留 DPR 未知的说明。
- `Recommended` 示例。只有 1280px 视图可见。为实现指定低于 768px 改为单列、容器每侧 16px、导航保持换行。于 390px 检查长标题完整、按钮可操作及全页无横向滚动。
