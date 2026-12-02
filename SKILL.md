---
name: guobao
description: "全国重点文物保护单位（国保）查询与统计分析：5108 项、8 批次、31 个省级行政区、六类文物，内置 SQLite 离线可用。支持多词 AND/OR、别名与繁简检索、年代归一（朝代/世纪/年份）与城市行政层级。凡文保/文化遗产的事实与统计提问（某处是不是国保、第几批、什么类别、哪个省市、什么年代；按省份/城市/批次/类别/年代检索、排行、交叉统计、时间线、数据质量）必须先用本技能查询，禁止凭记忆背名单。搜索词／触发词：国保、文物保护单位、全国重点文物保护单位、文保、文化遗产、不可移动文物、古建筑、古遗址、古墓葬、石窟寺、石刻、近现代史迹、历史人文、遗产名录、第八批国保、省份国保排行、批次统计、古建筑数量；English: Chinese cultural heritage, national key cultural relic protection units, Guobao, heritage sites, ancient architecture, archaeological sites, national heritage list."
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
6. **年代有原文与归一两个口径。** `era` 是上游自由文本（745 个值）；`--dynasty/--century/--year`
   走归一列（`era_dynasty/era_from/era_to`）。`--era 宋` 是 LIKE 原文，会带出「宋至清」等；
   问「宋朝有多少」优先用 `--dynasty 宋`，并说明北宋/南宋已归一到宋。
7. **城市排行只算市级。** `city` 字段混有地级市、县级市、区、县；`rank/stats --by city`
   只统计 `admin_level='市'`，输出末尾会注明未计入的区/县级条数。

## 命令

```bash
# 关键词检索（名称/地址/年代/简介全文）
python3 tools/guobao.py search 故宫
python3 tools/guobao.py search 石窟 --province 山西 --limit 10

# 多词：默认 AND（每个词都要命中）；--any 为 OR
python3 tools/guobao.py search "山西 石窟" --limit 10 --total
python3 tools/guobao.py search "故宫 莫高窟" --any --limit 10
# 别名与繁简写法自动归一（紫禁城→故宫、千佛洞→莫高窟、云岗→云冈、趙州橋→赵州桥）
python3 tools/guobao.py search 紫禁城
python3 tools/guobao.py search 趙州橋

# 结构化过滤
python3 tools/guobao.py query --province 山西 --batch 7 --category 古建筑 --limit 20 --total
python3 tools/guobao.py query --city 杭州市 --era 宋
python3 tools/guobao.py query --dynasty 宋 --limit 20 --total      # 北宋/南宋并入宋
python3 tools/guobao.py query --century 11 --limit 20 --total      # 年代区间与 11 世纪重叠
python3 tools/guobao.py query --year 1930 --limit 20 --total       # 公元前用负数
python3 tools/guobao.py query --city-level 市 --limit 20 --total   # 市/区/县/其他

# 详情（编号或名称；同名多条列候选，用 --pick 选择）
python3 tools/guobao.py show 故宫
python3 tools/guobao.py show 兴国寺塔
python3 tools/guobao.py show 兴国寺塔 --pick 2
python3 tools/guobao.py show 1-1-001

# 统计
python3 tools/guobao.py stats                         # 全景：批次/类别/省份 Top
python3 tools/guobao.py stats --by province --top 15
python3 tools/guobao.py stats --by category
python3 tools/guobao.py stats --by dynasty             # 归一后的朝代分布
python3 tools/guobao.py stats --cross batch,category   # 批次×类别交叉表
python3 tools/guobao.py rank --by city --top 20        # 只算市级，末尾注明区/县级
python3 tools/guobao.py timeline                       # 批次时间线

# 质量与导出
python3 tools/guobao.py quality
python3 tools/guobao.py export --format csv --out all.csv
python3 tools/guobao.py audit                          # 与 31 个源 JSON 对账（sha256）
```

WorkBuddy 包内没有源 JSON，`audit` 自动降级为库内一致性检查（记录数/索引/重复/批次）。

## 结果怎么读

- 列表行：`名称｜省·市·区｜第N批（年份）｜类别｜年代`。
- 详情：编号、级别、批次、类别、位置、地址、年代、简介、历史价值、来源、数据质量、地图检索链接。
  地图链接只用「名称 省 市」拼检索词，不含坐标，不要当成精确位置。
- `show` 同名多条（如「兴国寺塔」3 条）默认列候选（序号/名称/省市/批次/uid），
  `--pick N` 看第 N 条；`--json` 单条输出单对象，多条输出 `{"matches":[...]}`。
- `category` 已由上游英文 slug 归一为中文六类：古建筑、古遗址、古墓葬、石窟寺及石刻、近现代重要史迹及代表性建筑、其他。
- `sources_json` 是上游给的出处列表（覆盖率约 25%）；没有出处不等于不可靠，但引用时要说明。
- `--century N` 是**重叠语义**：年代区间与 `100N-99 ~ 100N` 有交集即命中（「宋」960–1279 会命中 11 世纪）。
  `--year` 同理只判断年份落在区间内，不代表该年始建。

## 数据边界（2026-03 快照）

| 项 | 数值 |
|---|---|
| 记录总数 | **5108**（上游 5109，剔除 1 条重复） |
| 批次 | 1:180｜2:62｜3:258｜4:250｜5:521｜6:1081｜7:**1944**｜8:**812**（762 处 + 50 处合并项） |
| 类别 | 古建筑 2149｜古遗址 1199｜近现代 975｜古墓葬 425｜石窟寺及石刻 325｜其他 35 |
| 字段覆盖 | 名称/批次/省份/类别/年代 100%；年代归一 99.7%（5092/5108）；简介 0%、历史价值 0%、地址 0%、区县 0.4%、来源 24.9% |
| 城市层级 | 市级 1563 条 / 区 967 条 / 县（含旗）2570 条 / 跨省等其他 8 条 |
| 官方口径 | 第八批公布 762 处、另有 50 处与现有国保合并；全国 8 批共 5058 处。本库 5108 条 = 5058 处 + 50 处合并项（上游按独立记录计） |
| 已知偏差 | ① 上游 `PROGRESS.md` 声称「仅 7 条示例」，与数据文件不符，以数据文件为准；② 上游把同一处「八宝山革命公墓」登记两行（7-1991-5-330 与 7-1944-5-331），本库按官方编号保留前者、剔除后者，故 5109 → 5108；③ 16 条 era 未产生朝代标签：6 条为非断代文本（远古/传说时代/更新世/石器时代/离），仅保留原文；其余 10 条是 1644 年前的纯年份/世纪文本（如「1080年」「13世纪至18世纪」），只归一年份区间、不猜朝代 |

## 环境

- Python ≥3.9（仅标准库）、SQLite ≥3.40（FTS5）；`zhconv` 可选，用于繁简变体，缺失时检索退化为不做繁简、不报错。
- 重建：`python3 tools/guobao.py build --data-root sources/data/national-level`（约 0.2 秒，2.6 MB）。
- 代码 MIT；数据版权与使用条款见 `DATA-SOURCE.md`，上游未附 LICENSE，对外分发前请先核对授权。
