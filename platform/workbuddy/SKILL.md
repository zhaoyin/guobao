---
name: "guobao"
display_name: "国保·全国重点文物保护单位"
display_name_en: "National Key Cultural Heritage Sites of China"
description: "全国重点文物保护单位（国保）查询与统计分析：5108 项、8 批次、31 个省级行政区、六类文物。支持关键词（多词 AND/OR、别名、繁简）检索，按省份/城市/批次/类别/年代/朝代/世纪/年份/城市层级检索、排行、交叉统计、数据质量检查。触发词：国保、文物保护单位、全国重点文物保护单位、文保、文化遗产、古建筑、古遗址、古墓葬、石窟寺、石刻、近现代史迹、第八批国保、山西国保。查不到就说查不到，不凭记忆编造批次与名录。"
description_zh: "全国重点文物保护单位（国保）结构化检索与统计分析。关键词多词 AND/OR、别名与繁简归一、朝代/世纪/年份过滤、城市行政层级口径、按维度排行与批次×类别交叉表、时间线、数据质量报告、CSV/JSON 导出。数据来自 china-cultural-heritage 开源数据集（5108 条，含第八批 50 处合并项），离线内置 SQLite。"
description_en: "Search and analyze China's National Key Cultural Heritage Sites (Guobao) — 5,108 sites across 8 batches and 31 provincial-level regions. Supports multi-term AND/OR, alias and traditional/simplified Chinese matching, dynasty/century/year filters, city-level statistics, ranking, cross-tabulation, data-quality audit, and CSV/JSON export. Built-in SQLite, works offline."
version: "0.2.0"
author: "guobao maintainers"
examples_zh:
  - "山西第七批国保有哪些古建筑"
  - "故宫是第几批国保，什么类别"
  - "各省国保数量排行"
examples_en:
  - "Which ancient buildings are in Shanxi's 7th batch"
  - "Which batch is the Forbidden City in"
  - "Rank provinces by number of heritage sites"
---

# 国保·全国重点文物保护单位

内置 SQLite（2.6 MB），覆盖 **5108 项**全国重点文物保护单位、**8 个批次**、**31 个省级行政区**、
六类文物（古建筑、古遗址、古墓葬、石窟寺及石刻、近现代史迹、其他），离线可用、无需下载。

## 何时触发

- 查某处文保：是不是国保、第几批、什么类别、在哪个省市、什么年代。
- 按省份/城市/批次/类别/年代/朝代/世纪/年份筛选与计数；做排行、交叉统计、时间线。
- 数据质量核对：字段缺失、重复编号、批次越界。

## 命令

```bash
python3 scripts/guobao.py search 故宫                 # 关键词
python3 scripts/guobao.py search "山西 石窟" --total  # 多词 AND
python3 scripts/guobao.py search 紫禁城               # 别名 → 故宫
python3 scripts/guobao.py query --province 山西 --batch 7 --category 古建筑 --limit 20
python3 scripts/guobao.py query --dynasty 宋 --limit 20 --total
python3 scripts/guobao.py query --century 11 --limit 20 --total
python3 scripts/guobao.py query --year 1930 --limit 20 --total
python3 scripts/guobao.py query --city-level 市 --limit 20 --total
python3 scripts/guobao.py show 故宫                   # 详情（按名称或编号）
python3 scripts/guobao.py show 兴国寺塔 --pick 2      # 同名多条时选第 N 条
python3 scripts/guobao.py stats                       # 全景：批次/类别/省份
python3 scripts/guobao.py stats --by province --top 15
python3 scripts/guobao.py stats --by dynasty           # 归一后的朝代分布
python3 scripts/guobao.py stats --cross batch,category
python3 scripts/guobao.py rank --by province
python3 scripts/guobao.py rank --by city --top 20      # 只算市级，注明区/县级
python3 scripts/guobao.py timeline                    # 批次时间线
python3 scripts/guobao.py quality                     # 数据质量
python3 scripts/guobao.py export --format csv --out out.csv
python3 scripts/guobao.py audit                       # 与源 JSON 对账（31 文件 sha256）
```

## 回答纪律

1. 批次、类别、省份、数量一律以命令输出为准，不凭记忆。
2. 命令无结果就说「本数据集未收录」，不推测未收录项是否存在。
3. 上游数据集的 `description`（简介）与 `historical_value`（历史价值）字段基本空缺（覆盖率 0%），
   不要编造这两类内容；需要叙述时明确说「数据集无简介，以下为外部资料」。
4. 统计口径：一条记录计一项国保；跨省合并项目按上游归属省计。
5. **口径提示**：本库 5108 条 = 官方 5058 处 + 第八批 50 处「与现有国保合并」项目（上游按独立记录计）；其中 1 条上游重复（八宝山革命公墓）已剔除。答总数时把这两句带上，别与官方 5058 混说。
6. 年代有两个口径：`--era` 匹配上游原文（「宋」会带出「宋至清」），问朝代数量优先用 `--dynasty`；
   `--century/--year` 是区间重叠语义，不代表始建年。城市排行只算市级，区/县级已注明未计入。
