"""guobao 核心包：全国重点文物保护单位（国保）的结构化检索与分析。

模块：
- db      : schema、连接、meta
- ingest  : 31 个省级 JSON → heritage 表 + 全文倒排 + 年代/行政层级归一
- era     : 自由文本年代 → 规范朝代标签 + 起止年
- aliases : 同一处别名表（查询期展开）
- hanzi   : zhconv 可选的繁简变体
- search  : 关键词 + 结构化过滤
- stats   : 批次/省份/类别/年代统计与交叉表
- audit   : 源数据一致性（数量/字段覆盖/重复/批次）
- format  : 人读文本 / JSON / Markdown 渲染
"""

__version__ = "0.2.0"
SKILL_NAME = "guobao"
DISPLAY_NAME = "国保·全国重点文物保护单位"
