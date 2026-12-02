# 国保·全国重点文物保护单位（guobao）

中国**全国重点文物保护单位**（国保）的结构化检索与分析技能：5108 项、8 批次、31 个省级行政区、
六类文物，装进一个 **2.6 MB 的 SQLite**，离线可用、仅标准库依赖（`zhconv` 可选）、
WorkBuddy 包内嵌数据库（未压缩 <3 MB）。

> 搜索关键词：国保、文物保护单位、全国重点文物保护单位、文保、文化遗产、古建筑、古遗址、
> 古墓葬、石窟寺、石刻、近现代史迹、历史人文、遗产名录。

## 快速开始

```bash
python3 tools/guobao.py build          # 从 sources/data/national-level 建库（0.2 s）
python3 tools/guobao.py audit          # 与 31 个源 JSON 对账
python3 tools/guobao.py stats           # 全景
python3 tools/guobao.py search 故宫
python3 tools/guobao.py search "山西 石窟" --total
python3 tools/guobao.py search 紫禁城   # 别名 → 故宫
python3 tools/guobao.py show 兴国寺塔   # 同名 3 条，列候选
python3 tools/guobao.py query --province 山西 --batch 7 --category 古建筑 --total
python3 tools/guobao.py query --dynasty 宋 --century 11 --city-level 市
```

## 能回答什么

- 某处文保：是不是国保、第几批、类别、省市、年代、来源；详情附高德/百度地图检索链接。
- 检索：多词 AND（`--any` 为 OR）、同一处别名（紫禁城→故宫、千佛洞→莫高窟）、繁简写法；
  每个词都做子串校验，避免二元索引跨字假阳性。
- 年代：`--dynasty`（北宋/南宋归一到宋）、`--century`、`--year` 走归一后的朝代与年代区间；
   原 `--era` 保留为上游原文 LIKE 查询。
- 筛选：按省份/城市/批次/类别/年代/城市行政层级（市/区/县/其他）任意组合。
- 统计：批次分布、类别结构、朝代分布、省份/城市排行（只算市级并注明区/县级）、
  批次×类别交叉表、时间线。
- 质量：字段覆盖、重复编号、批次越界、与源文件 sha256 对账。
- 导出：CSV / JSON 全量。

## 数据来源

`https://github.com/lingdian1226/china-cultural-heritage`，commit `0dbd96e`（2026-03-06），
31 个省级 JSON、5108 条记录（上游 5109，剔除 1 条重复）。详细口径与已知偏差见 [DATA-SOURCE.md](DATA-SOURCE.md) 和 `SKILL.md`。
上游未附 LICENSE，对外分发前请先核对授权；本仓库代码为 MIT。

## 目录

```
SKILL.md                 技能说明（DSH）
sources/data/            上游 31 个省级 JSON（数据真源）
sources/scripts/         上游导入/校验脚本（溯源用）
data/heritage.db         构建产物（2.6 MB，schema v2）
tools/guobao.py          CLI
tools/wk/                db/ingest/search/stats/audit/format + era/aliases/hanzi
tools/build_workbuddy_pkg.py  WorkBuddy 打包（内嵌数据，未压缩 ≤3 MB）
tests/                   unittest（41 条）
platform/workbuddy/      WorkBuddy 版 SKILL.md 与图标
docs/                    验收报告与发布说明
```
