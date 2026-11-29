---
name: guobao
description: "全国重点文物保护单位（国保）查询与统计分析：5108 项、8 批次、31 个省级行政区、六类文物，内置 SQLite 离线可用。凡文保/文化遗产的事实与统计提问（某处是不是国保、第几批、什么类别、哪个省市、什么年代；按省份/城市/批次/类别/年代检索、排行、交叉统计、时间线、数据质量）必须先用本技能查询，禁止凭记忆背名单。搜索词／触发词：国保、文物保护单位、全国重点文物保护单位、文保、文化遗产、不可移动文物、古建筑、古遗址、古墓葬、石窟寺、石刻、近现代史迹、历史人文、遗产名录、第八批国保、省份国保排行、批次统计、古建筑数量；English: Chinese cultural heritage, national key cultural relic protection units, Guobao, heritage sites, ancient architecture, archaeological sites, national heritage list."
---

# 国保·全国重点文物保护单位查询分析

内置 SQLite：**5108 项**、**8 个批次**、**31 个省级行政区**、六类文物，离线、零网络依赖。
数据来自开源数据集 `lingdian1226/china-cultural-heritage`（commit `0dbd96e`），见 `DATA-SOURCE.md`。

## ⛔ 铁律

1. **先查询，再回答。** 是不是国保、第几批、什么类别、哪个省市、多少项——一律以命令输出为准。
2. **统计口径照命令。** 一项国保一条记录；跨界/合并项目按上游归属省计，不自行拆分或合并。
3. **不编造名录与简介。** 上游数据集的「简介/历史价值」字段基本为空（覆盖率 0%），
   需要叙述时明确标注「数据集无简介，以下为外部资料」；查不到就说「本数据集未收录」。
4. **不把省保/市保混进国保。** 本库只收全国重点文物保护单位；问省保要说明本库未收录。
5. **数量会随上游更新。** 回答带上「本数据集共 5108 项（上游 5109 条，已剔除 1 条重复；含第八批 50 处合并项）」这类口径说明。

## 命令

```bash
# 关键词检索（名称/地址/年代/简介全文）
python3 tools/guobao.py search 故宫
python3 tools/guobao.py search 石窟 --province 山西 --limit 10

# 结构化过滤
python3 tools/guobao.py query --province 山西 --batch 7 --category 古建筑 --limit 20 --total
python3 tools/guobao.py query --city 杭州市 --era 宋

# 详情（编号或名称）
python3 tools/guobao.py show 故宫
python3 tools/guobao.py show 1-1-001

# 统计
python3 tools/guobao.py stats                         # 全景：批次/类别/省份 Top
python3 tools/guobao.py stats --by province --top 15
python3 tools/guobao.py stats --by category
python3 tools/guobao.py stats --cross batch,category  # 批次×类别交叉表
python3 tools/guobao.py rank --by city --top 20
python3 tools/guobao.py timeline                      # 批次时间线

# 质量与导出
python3 tools/guobao.py quality
python3 tools/guobao.py export --format csv --out all.csv
python3 tools/guobao.py audit                          # 与 31 个源 JSON 对账（sha256）
```

WorkBuddy 包内没有源 JSON，`audit` 自动降级为库内一致性检查（记录数/索引/重复/批次）。

## 结果怎么读

- 列表行：`名称｜省·市·区｜第N批（年份）｜类别｜年代`。
- 详情：编号、级别、批次、类别、位置、地址、年代、简介、历史价值、来源、数据质量。
- `category` 已由上游英文 slug 归一为中文六类：古建筑、古遗址、古墓葬、石窟寺及石刻、近现代重要史迹及代表性建筑、其他。
- `sources_json` 是上游给的出处列表（覆盖率约 25%）；没有出处不等于不可靠，但引用时要说明。

## 数据边界（2026-03 快照）

| 项 | 数值 |
|---|---|
| 记录总数 | **5108**（上游 5109，剔除 1 条重复） |
| 批次 | 1:180｜2:62｜3:258｜4:250｜5:521｜6:1081｜7:**1944**｜8:**812**（762 处 + 50 处合并项） |
| 类别 | 古建筑 2149｜古遗址 1199｜近现代 975｜古墓葬 425｜石窟寺及石刻 325｜其他 35 |
| 字段覆盖 | 名称/批次/省份/类别/年代 100%；简介 0%、历史价值 0%、地址 0%、区县 0.4%、来源 24.9% |
| 官方口径 | 第八批公布 762 处、另有 50 处与现有国保合并；全国 8 批共 5058 处。本库 5108 条 = 5058 处 + 50 处合并项（上游按独立记录计） |
| 已知偏差 | ① 上游 `PROGRESS.md` 声称「仅 7 条示例」，与数据文件不符，以数据文件为准；② 上游把同一处「八宝山革命公墓」登记两行（7-1991-5-330 与 7-1944-5-331），本库按官方编号保留前者、剔除后者，故 5109 → 5108 |

## 环境

- Python ≥3.9（仅标准库）、SQLite ≥3.40（FTS5）。
- 重建：`python3 tools/guobao.py build --data-root sources/data/national-level`（0.1 秒）。
- 代码 MIT；数据版权与使用条款见 `DATA-SOURCE.md`，上游未附 LICENSE，对外分发前请先核对授权。
