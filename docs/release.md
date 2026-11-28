# 发布与上架（guobao）

## 本地构建与验收

```bash
python3 tools/guobao.py build                 # JSON → SQLite（0.1 s，2.2 MB）
python3 tools/guobao.py audit                 # 31 个源文件 sha256 + 条数对账
python3 -m unittest discover -s tests         # 13 条测试
python3 tools/build_workbuddy_pkg.py          # 生成 dist/workbuddy-guobao-0.1.0.zip（≈638 KB，内嵌数据库）
```

`build_workbuddy_pkg.py --check` 只校验不打包；包内必须满足：SKILL.md 在根层、≤3 MB、
无 `.DS_Store`/`__MACOSX`、8 个必填字段、examples ≤3。

## WorkBuddy 上架

1. 开放平台「创建技能」：名称 `guobao`、显示名「国保·全国重点文物保护单位」、类目选「知识/教育」类。
2. 上传 `dist/workbuddy-guobao-0.1.0.zip`（638 KB，数据已内嵌，用户安装后**零下载**即可查询）。
3. 提交审核（约 7 个工作日）。
4. 过审后用这 8 条提问抽检：故宫是第几批 / 山西第七批古建筑有多少 / 各省国保排行 /
   古遗址最多的省 / 第八批公布年份 / 洛阳龙门石窟类别 / 杭州有哪些国保 / 全国国保总数。

## GitHub / Gitee（可选）

本技能很小（仓库约 3 MB，zip 638 KB），不需要分库与数据资产：

```bash
git init && git add -A && git commit -m "feat: guobao 国保查询分析技能"
gh repo create <owner>/guobao --public --source=. --remote=origin --push --description "国保·全国重点文物保护单位查询分析（5109 项，SQLite 内置）"
# Gitee：建仓库后 git push，并在 Release 附上 zip
```

数据版权提示：上游仓库未附 LICENSE，公开分发前请先确认授权；或只分发代码与构建脚本，
让用户自行运行 `fetch_data.py` 从上游拉取数据（当前 v0.1 内置数据，适合个人研究）。

## CI（模板）

`.github/workflows/release.yml`：推 `v*` 标签 → 建库 → 测试 → 打包 → 发布 zip 到 GitHub Release。
