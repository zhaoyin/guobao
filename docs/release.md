# 发布与上架（guobao）

## 本地构建与验收

```bash
python3 tools/guobao.py build                 # JSON → SQLite（约 0.2 s，2.6 MB，schema v2）
python3 tools/guobao.py audit                 # 31 个源文件 sha256 + 条数对账
python3 -m unittest discover -s tests         # 41 条测试
python3 tools/build_workbuddy_pkg.py --check  # 只校验包（未压缩 ≤3 MB）
python3 tools/build_workbuddy_pkg.py          # 生成 dist/workbuddy-guobao-0.2.0.zip（内嵌数据库）
```

`build_workbuddy_pkg.py --check` 只校验不打包；包内必须满足：SKILL.md 在根层、≤3 MB、
无 `.DS_Store`/`__MACOSX`、8 个必填字段、examples ≤3。

## WorkBuddy 上架

1. 开放平台「创建技能」：名称 `guobao`、显示名「国保·全国重点文物保护单位」、类目选「知识/教育」类。
2. 上传 `dist/workbuddy-guobao-0.2.0.zip`（数据已内嵌，用户安装后**零下载**即可查询）。
3. 提交审核（约 7 个工作日）。
4. 过审后用这 8 条提问抽检：故宫是第几批 / 山西第七批古建筑有多少 / 各省国保排行 /
   古遗址最多的省 / 第八批公布年份 / 洛阳龙门石窟类别 / 杭州有哪些国保 / 全国国保总数。

## GitHub / Gitee（可选）

本技能很小（仓库约 3.5 MB，DB 2.63 MB），不需要分库与数据资产：

```bash
git init && git add -A && git commit -m "feat: guobao 国保查询分析技能"
gh repo create <owner>/guobao --public --source=. --remote=origin --push --description "国保·全国重点文物保护单位查询分析（5108 项，SQLite 内置）"
# Gitee：建仓库后 git push，并在 Release 附上 zip
```

数据版权提示：上游仓库未附 LICENSE，公开分发前请先确认授权；或只分发代码与构建脚本，
让用户自行运行 `fetch_data.py` 从上游拉取数据（当前 v0.2 内置数据，适合个人研究）。

## CI（模板）

`.github/workflows/release.yml`：推 `v*` 标签 → 安装 `zhconv==1.4.3` → 建库 → 测试 → 打包校验，
只上传构建产物（artifact），**不写 Release**。发布由维护者把同一套 zip 同时上传 GitHub 与 Gitee，
并在两端下载核对 sha256；这样不会被 CI 用另一套字节覆盖（v0.2.0 曾因此出现 CI 版缺繁体副本的包）。

## v0.2.0（2026-12-02 发布）

- **详情链路**：`FIELDS` 补 `level`，`show` 文本模式恢复；同名多条列候选（序号/名称/省市/批次/uid），
  新增 `--pick N`；`--json` 单条仍输出单对象、多条输出 `{"matches":[...]}`；详情末尾追加
  高德/百度地图检索链接（`urllib.parse.quote` 拼名称+省市，不含坐标）。
- **检索召回**：关键词按 `[\s,，、;；]+` 切 token，默认 AND、`--any` 为 OR；每个 token 仍走
  「bigram FTS 粗筛 + `instr(search_text, token)` 子串校验」。新增 `tools/wk/aliases.py`
  （紫禁城↔故宫、千佛洞↔莫高窟、云岗↔云冈、赵州桥↔安济桥等，别名只认记录名精确相等）。
  `zhconv` 为可选依赖：建库时把名称的繁体变体写入 search_text（整段复制会让 DB 超 2.8 MB，
  故只做名称），查询期可用时再做繁简扩展；缺失时降级为不做繁简、不报错。
- **年代归一**：新增 `tools/wk/era.py`（规范朝代表 + 父级归一 + 四位年份/世纪/年代解析），
  库表增加 `era_dynasty/era_from/era_to`，schema 升到 v2；新增 `--dynasty/--century/--year`
  和 `stats --by dynasty`；`--era` 保留原文 LIKE 行为。
- **城市层级**：库表增加 `admin_level`（市/区/县/其他），新增 `--city-level`；
  `rank/stats --by city` 只算市级并注明「另有 N 条为区/县级，未计入城市排行」。
- **规模**：建库仍 5108 条；`data/heritage.db` 2,629,632 B（2.63 MB）；
  `build_workbuddy_pkg.py --check` 通过（15 条目，未压缩 2699 KB）；41 条测试通过。
- **发布**：GitHub/Gitee `v0.2.0` 各一份 `workbuddy-guobao-0.2.0.zip`（828,363 B，sha256 `4b44f556…`）；
  两端下载校验一致，tag CI 的自动发布已关闭。

## 已发布（2026-11-29）

| 渠道 | 地址 | 说明 |
|---|---|---|
| GitHub | https://github.com/zhaoyin/guobao | 公共仓库，topics：cultural-heritage / chinese-history / guobao / sqlite / agent-skill / workbuddy |
| GitHub Release | https://github.com/zhaoyin/guobao/releases/tag/v0.1.0 | 资产 `workbuddy-guobao-0.1.0.zip` |
| Gitee | https://gitee.com/uorder/guobao | 公共仓库，国内镜像 |
| Gitee Release | https://gitee.com/uorder/guobao/releases/tag/v0.1.0 | 同上 zip |

- zip：**653,769 B**，sha256 `ef57bf35e0d60b1b45f6bf8ad66f10978f70943f02e520dfe29b3e783a52680d`（v0.1.0，含 5109 条旧数据）
- 两个渠道的 zip 已对齐为同一份（GitHub 原先 CI 重建版本已用本地版本覆盖，CDN 需几分钟刷新；
  校验用 `?cb=<时间戳>` 绕过缓存）。
- 实测：从两个 Release 分别下载 zip → 解压 → `python3 scripts/guobao.py search 故宫 --db data/heritage.db`
  均返回「故宫/沈阳故宫/明故宫遗址」，`audit` PASS。


## 数据对账修订（v0.1.1，2026-11-29）

- **发现**：上游把同一处「八宝山革命公墓」登记了两行——`7-1991-5-330`（北京市八宝山革命公墓，近现代）
  与 `7-1944-5-331`（八宝山革命公墓，1950年）。第七批官方为 1943 处 + 2014 年增补 1 处 = 1944 处，
  上游库内却是 1945 条，正是重复行所致。
- **处理**：`tools/wk/ingest.py` 新增 `DEDUPE`，入库时剔除 `7-1944-5-331`（保留官方编号行），
  `audit` 按「源 5109 − 去重 1 = 5108」逐省核对；`meta` 记 `source_items` 与 `deduped`。
- **口径**：库内 **5108 条 = 官方 5058 处 + 第八批 50 处「与现有国保合并」项目**
  （官方公告的 762 处不含这 50 处合并项；上游按独立记录计）。
- **产物**：`dist/workbuddy-guobao-0.1.1.zip`，**655,253 B**，
  sha256 `fe2ca4d772b4516e0e35cc92e84cf1036561ce80afc8f79ec870c5673817ba31`；`python3 -m unittest discover -s tests` 14 项通过。
- **已上传（2026-11-29）**：GitHub `v0.1.1`、Gitee `v0.1.1` 各一份 `workbuddy-guobao-0.1.1.zip`，
  两端下载校验 sha256 均 = `fe2ca4d7…`；旧 `v0.1.0` 发布说明已加「请用 v0.1.1」提示。
- **注意（历史）**：v0.1.1 时 CI 会在推标签时自动建 Release，CI 包与本地包字节不同，
  最终把两端资产统一覆盖成本地包。2026-12 起 CI 改为只验证、不发布，见「CI（模板）」。
