---
name: editable-relationship-schematic
description: >-
  从科研材料（论文文字、草图、数据表）生成或编辑可复用、可追溯的科研示意图/机制图/流程图/图表，
  交付分层可编辑 SVG、真实 PNG 与矢量 PDF，并保留来源、修改与导出检查记录。当任务要求
  「科研示意图/机制图/流程图/概念图生成与编辑」「从文字或表格画实体—关系图」「编辑已有图稿只改一处」
  「数据表驱动图例重绘」「输出可编辑 SVG+PNG+PDF 并做导出检查」时使用。不用于统计检验与数值建模、
  海报/封面版式设计、艺术插画美化、论文正文写作或文献综述。
---

# editable-relationship-schematic

把来源材料变成「可追溯、可继续编辑、可合规导出」的科研示意图。核心不是画得漂亮，
而是三个可检验点：每个实体/关系/数值/单位都能追溯到材料；图例、颜色、标记与数据逐项
一致；交付物同时含可编辑源文件（分层 SVG）与真实 PNG、PDF。

## 何时使用 / 不何时使用

使用：材料中要提取实体与关系并成图（机制图、流程图、通路图、结构关系图、时间线），
或编辑已有图稿只改指定关系/标签并保留其余图层，或把数据表画成带图例的图表。

不使用：统计方法的数值计算与检验；海报/封面排版、艺术插画与美化；正文写作与文献综述。

## 输入发现（评测环境）

评测器把作品装在 `/skills/weekly-skill`，输入在 `/input`：

- `/input/case.json`：`case_id`、`output_contract`、任务说明、材料文件清单。
- `/input/task.md`：本题具体任务（生成 or 编辑、目标图型、约束）。
- `/input/` 下的实际材料：论文 PDF、文本、数据表（csv/tsv/xlsx）、草图等。

先读 `case.json` 与 `task.md`，再读实际材料。PDF 用 `pdftotext` 或自带的 PDF 解析取文本，
需要图面细节时用 `pdftoppm` 转图片看原图。**不凭题名、领域标签或预设文件名补造内容。**

## 执行顺序

1. 列检查表：原始材料清单、任务要求、编辑范围（改哪些）、禁止改动项、目标格式与画布/导出参数。
2. 读材料 → 提取实体与关系（见下方「提取」）→ 写 `model.json`。
3. 运行确定性脚本出图、导出、检查。
4. 复核检查结果，修复硬失败，写 `result.json`。
5. 预算内尽早落盘首版（64 次模型请求、900 秒、单次 ≤16384 tokens），再增量改进。

## 提取：写 model.json（LLM 判断，非脚本代做）

在 `<work>/model.json` 写提取结果，schema 见 `scripts/schema.json`。字段含义：

- `task_type`: `schematic`（实体关系图）或 `chart`（数据表成图）。
- `entities[]`: `id`（稳定，后续编辑不变）、`label`、`type`（protein/gene/compound/cell/
  process/complex/compartment/measurement/group/other）、`group`（并列边界）、`parent`
  （包含关系）、`value`/`units`/`proportion`（数值、单位、相对比例）、`source[]`（出处）。
- `relationships[]`: `id`、`from`、`to`、`kind`、`effect`、`directed`、`label`、`reversible`、`source[]`。

关系类型、方向、单位与来源的判定规则见 `references/relationship_grammar.md`。要点：

- 五类关系必须分清：`containment`（包含，用 parent 表达）、`parallel`（并列，用 group 表达）、
  `temporal`（时序，先→后）、`upstream_downstream`（上下游）、`causal`（因果，cause→effect）。
- `from` 永远是上游/原因/先发生者；`to` 是下游/结果/后发生者。
- `causal.effect=inhibition|repression` 用 T 形杠头，`activation|phosphorylation|binding|
  conversion|leads_to` 用箭头头。禁止把抑制画成箭头。
- 数值、单位只从材料原样摘录，不推算、不改写；相对倍数写 `proportion` 并注明是相对量。
- 每个实体/关系都写 `source`（`来源定位: 原文证据`），拿不准的写 `推断:` 并进 `uncertainty`。

子图：多个面板时写 `subfigures[]`（`label` 为 A/B/C，`entity_ids` 指定归属）。
图例：可显式写 `legend[]`（`maps_to` 写 `effect=...`/`type=...`/`series=...`），
不写则脚本按实际用到的 effect/type/series 自动生成。

## 脚本接口（确定性部分）

脚本在 `scripts/`，用 Python 3（标准库 + numpy + matplotlib）。从包内相对路径调用，
不依赖进程工作目录。

```
python <skill>/scripts/run_pipeline.py --input /input --work /app/work --output /app/output
python <skill>/scripts/run_pipeline.py --input /input --work /app/work --output /app/output --edit /app/work/edits.json
```

- 生成模式：读 `<work>/model.json` → 布局 → 分层 SVG + 300dpi PNG + 矢量 PDF → 检查 → `result.json`。
- 编辑模式：`<work>/model.json` 是**原稿**，`<work>/edits.json` 是修改指令；脚本应用修改、
  比较前后边集合、渲染原稿(`*.original.*`)与改后(`*.svg/png/pdf`)、写 `diff.json`。

edits.json 指令示例：

```json
{"edits": [
  {"op": "relabel", "target": "entity:e1", "new_label": "PKB"},
  {"op": "set_effect", "target": "relation:r1", "new_effect": "inhibition", "new_label": "inhibits"},
  {"op": "remove_relation", "target": "relation:r2"},
  {"op": "add_relation", "id": "r9", "from": "e3", "to": "e4", "kind": "causal", "effect": "activation"},
  {"op": "update_value", "target": "entity:e5", "new_value": 10, "new_units": "µM"},
  {"op": "update_series", "target": "series:s1", "index": 2, "new_value": 4.5}
]}
```

脚本模块（可直接 import 复用）：

- `scripts/schematic.py`: 校验模型、确定性布局（分组边界、标签尺寸避让、子图编号）、
  边集合比较 `diff_models()`、编辑应用 `apply_edits()`。
- `scripts/chart.py`: 数据表（类别 × 系列）→ 柱状/折线图 + 图例，`chart_diff()`。
- `scripts/render.py`: 同一绘图原语渲染为分层 SVG / PNG / PDF，并做几何与导出检查。
- `scripts/run_pipeline.py`: 编排入口。

## 布局与校验（脚本自动做，Agent 复核）

布局按分组边界和标签尺寸避让；子图编号、图例用稳定 ID（`entity-e1`、`edge-r1`、
`panel-a`、`legend-...`）。编辑时对未改对象保持稳定：布局由模型确定性重算，只改标签或
effect 时未改实体的 ID 与位置不变，仅目标对象变化。

`checks.json` 检查项：反向箭头/双向对/自环、抑制是否误画成箭头、边交叉、越出画框、
字号低于最小阈值、标签溢出、实体框重叠、图例与 effect/type/series 映射、来源缺失。

- `fail` 必须修复：自环、抑制画成箭头、越框、无效引用、导出失败。
- `warn` 需人工确认：交叉（可调顺序减少）、双向对（确认是否为反馈环并标 `reversible`）、
  小字号、来源缺失。
- 修复后重跑脚本，直到 `fail==0`；无法消除的 `warn` 写进 `result.json` 的 `limitations`。

## 交付与 result.json

产物写 `/app/output`：`<task_type>.svg/.png/.pdf`（编辑题另含 `.original.svg/.png/.pdf`）、
`model.json`（或 `model.before.json`/`model.after.json`）、`diff.json`、`checks.json`、
`provenance.json`、`result.json`。

`result.json` 必须保留 `case_id` 和 `output_contract` 全部字段，并写明：状态
（success/partial/failed）、主结果文件、来源定位、不确定性、修改记录、检查摘要、局限。
区分「缺材料」「无法判断」「执行失败」；部分完成时明确缺口。产物从实际文件生成，路径可打开。

## 失败分支

- 材料缺失：仍可交付但把缺失项写进 `limitations`，状态 `partial`，不得补造数据。
- 描述矛盾（如同时说激活和抑制、两个互相矛盾的浓度）：两个都保留，标 `uncertainty`，
  用原文证据并列，不擅自选一个。
- 数据与图例不符：以数据为准重绘图例，并把不一致写进 `changes`。
- 字体缺失：SVG/PDF 用通用字体族（Arial/Helvetica），PDF 嵌入 TrueType；导出失败则记录并重试一次。
- 脚本异常：`run_pipeline.py` 捕获异常写 `status=failed` 与错误信息，不静默。

## 本地自测

`checks/` 含合成示例（已标为合成，不冒充正式案例）与三条路径：正常生成、改一处联动、
缺失/冲突异常。本地用 `python checks/run_tests.py` 跑通；评测环境不依赖 `checks/`。

## 复用资源

`references/relationship_grammar.md`（关系语法）、`references/export_presets.json`
（期刊导出参数）、`scripts/schema.json`（模型 schema）、`examples/`（最小调用示例）。
