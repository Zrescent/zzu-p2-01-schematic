# 科研示意图生成与编辑（editable-relationship-schematic）· 提交说明

## 好任务

科研论文、答辩稿、基金本子里的示意图/机制图/流程图，最常翻车的不是「画得丑」，
而是**科学上画错**：抑制画成激活、上下游颠倒、包含画成并列、图里冒出材料中不存在的
基因名/浓度/时间点、图例与数据表对不上；且交付只有位图，改一个标签就要整张重画。
本 Skill 把「材料 → 实体关系抽取 → 可编辑图稿 → 合规导出」这条链路做成可复用、可复核
的最小成果，判断标准是可追溯性、图例数据一致性和可编辑源文件三个可检验点，而非美观程度。

## 好作品

包内自包含、不依赖本机路径或个人文件，安装到 `/skills/weekly-skill` 后即可独立运行：

- `SKILL.md`：触发条件、输入发现、执行顺序、提取规则、脚本接口、失败分支、复核办法。
- `scripts/schematic.py`：模型校验、确定性布局（分组边界、标签避让、子图编号、稳定 ID）、
  边集合比较与编辑应用。
- `scripts/chart.py`：数据表（类别 × 系列）驱动柱状/折线图与图例，改动数据即重绘。
- `scripts/render.py`：同一绘图原语渲染为分层可编辑 SVG、300dpi PNG、嵌入字体的矢量 PDF，
  并做反向箭头、交叉、越框、小字号可读性、图例映射、来源缺失检查。
- `scripts/run_pipeline.py`：编排入口，读 `case.json`/`task.md`/材料，输出产物与 `result.json`。
- `scripts/schema.json`、`references/relationship_grammar.md`、`references/export_presets.json`：
  模型 schema、五类关系判定规则、期刊导出预设。
- `checks/`：合成自测（正常 / 编辑联动 / 异常）三条路径，不冒充正式案例。

核心设计取舍：

- **抽取用 LLM 判断，绘图用确定性脚本**。科学判断（关系类型、方向、effect、单位）由 Agent
  依据材料完成并写进 `model.json`；布局、渲染、导出、检查全部确定性，可复现、可复核。
- **稳定 ID + 确定性布局**。实体/关系/图例/子图都用稳定 ID；编辑时只改目标对象，未改对象
  位置与 ID 不变，用前后边集合 diff 证明「改一处不扰动其余」。
- **抑制 = T 形杠头，绝不画箭头**。这是机制图最常见的硬伤，脚本在几何层面强制并在
  checks 里复核。
- **同一绘图原语渲染 SVG/PNG/PDF**，三者几何一致；SVG 分层可编辑、文字可选，PDF 嵌入字体。

## 好效果

按题目评分维度自查（**未做真实对照，不编造得分或提速数字**）：

- 实际效果：走通「材料→抽取→布局→SVG/PNG/PDF→检查」，实体/关系/方向/单位带出处；
  覆盖包含、并列、时序、上下游、因果五类关系与图例、子图编号。
- 使用增益：把「改一个标签要整张重画」变成「改一处、其余图层不动」的确定性编辑；
  数据表改值即重绘图例与图。真实增益需平台用固定案例对照验证。
- 创新增益：从文字/表格解析实体关系、数据驱动图例重绘、导出前合规检查，是基础 Agent 与
  现成绘图工具通常不具备的能力；边界在「不做统计检验、不做版式美化」。
- 可靠体验：异常（缺材料、矛盾、导出失败）均落 `result.json` 的 `limitations`/`status`，
  不静默、不补造。
- 生态贡献：关系语法、期刊导出预设、模型 schema 可直接复用。

## 依赖与安装

- Python 3.8+，标准库 + `numpy` + `matplotlib`（评测环境预装）。
- 无需联网、无第三方绘图二进制依赖；PDF 文本抽取可用 `pdftotext`（可选）。

## 最小调用示例（示意输出，非正式案例）

输入 `<work>/model.json`（示意，实体/关系均为合成示例，非任何真实论文）：

```json
{
  "schema": "editable-relationship-schematic/1.0",
  "task_type": "schematic",
  "title": "synthetic pathway demo",
  "entities": [
    {"id": "e1", "label": "MEK", "type": "protein", "source": ["synthetic: example"]},
    {"id": "e2", "label": "ERK", "type": "protein", "source": ["synthetic: example"]}
  ],
  "relationships": [
    {"id": "r1", "from": "e1", "to": "e2", "kind": "upstream_downstream",
     "effect": "phosphorylation", "label": "phosphorylates", "source": ["synthetic: example"]}
  ]
}
```

调用：

```
python scripts/run_pipeline.py --input tests/input --work tests/work --output tests/output
```

示意输出：`tests/output/schematic.svg`（分层可编辑）、`schematic.png`（300dpi）、
`schematic.pdf`（嵌入字体）、`checks.json`、`provenance.json`、`result.json`。
完整示例见 `examples/example_model.json` 与 `examples/example_edit.json`。

## 局限与适用条件

- 本 Skill 处理流程/结构/概念示意图与数据表图表；不做统计检验、数值建模、海报封面与艺术插画。
- 布局是启发式（分层 + 分组 + 标签避让），对非常复杂、边密度高的图可能仍需人工微调；
  交叉和重叠以 `warn` 报告而非自动最优。
- 字体嵌入依赖 matplotlib 的 PDF 后端；目标期刊的精确字体/色彩空间要求以
  `references/export_presets.json` 为起点，需按具体期刊核对。
