# 关系语法：五类关系的判定与画法

本文件是提取和校验关系的稳定规则。提取时先判关系类型，再定方向和
`effect`，最后写来源。方向一旦画反或类型判错，机制图就产生科学错误。

## 五类关系

| kind | 含义 | 方向规则 | 绘制 | 常见错误 |
| --- | --- | --- | --- | --- |
| `containment` 包含 | A 是 B 的组成部分/成员 | 无箭头，用 `parent` 表达几何包含 | 子实体画在父实体边界框内 | 把「成员属于复合物」画成并列或因果箭头 |
| `parallel` 并列 | 同级、互相独立或共同起作用 | 无方向 | 共享一个 `group` 边界，成员并排 | 把并列成员画成上下游箭头 |
| `temporal` 时序 | 先后发生 | 从先到后（T0→T1→T2） | 有向箭头 | 时间点颠倒、漏掉时间单位 |
| `upstream_downstream` 上下游 | 通路/流程中的先后环节 | 从上游到下游 | 有向箭头 | 上下游颠倒、把反馈环画成单向链 |
| `causal` 因果 | 一方引起另一方 | 从 cause 到 effect | 有向箭头；`effect=inhibition` 用 T 形杠头 | 抑制画成激活（箭头头）、激活画成抑制 |

## 方向与 effect

- `from` 永远是上游/原因/先发生者，`to` 永远是下游/结果/后发生者。不要用
  「to 指向 from」表示抑制：抑制也是「A 作用于 B」，只是作用符号是杠不是箭头。
- `causal` 必须填 `effect`：
  - 正向：`activation`、`phosphorylation`、`binding`、`conversion`、`leads_to` → 箭头头。
  - 负向：`inhibition`、`repression` → T 形杠头。
- `upstream_downstream`、`temporal` 若没有明确的激活/抑制语义，`effect` 可填
  `leads_to` 或 `none`。
- 反馈环（如负反馈）必须同时标 `reversible: true` 或加一条反向关系，并在
  `label` 写明是 feedback，避免被检查项当成「反向箭头」误报。

## 数值、单位与相对比例

- 数值和单位只能从材料中原样摘录；材料没有的浓度、时间点、倍数一律不写。
  单位字符串保持原样（`µM`、`h`、`mg/mL`、`%`），不自行换算或改写。
- `value` + `units` 放在实体上；`proportion` 是相对大小提示（0.3–4，默认 1），
  用于区分「高表达 vs 低表达」这类相对量，不用于伪造绝对值。
- 若材料只给了相对关系（A 是 B 的 2 倍），把倍数写进 `proportion` 并在
  `source` 引用原句，不要把推断值写成实测值。

## 来源记录（provenance）

每个实体和关系都写 `source` 数组，格式为 `来源定位: 原文证据`，例如：

- `"fig03 panel A: 图中 ERK 框内标注 'ERK'"`
- `"table 1 row 2: 'IL-6 (pg/mL) 48h = 120.5'"`
- `"text Results §2.3: 'MEK phosphorylates ERK'"`

`source` 必须能让人回到原文件核对；拿不准的地方写 `"推断: ..."` 并放进
`uncertainty`，不要把推断写成原文事实。
