# Phase 2 交接

**2026-11-29，Phase 2 首批任务已获授权。** 范围为领域分类、关联检索及桌面审核补验。鸿蒙、跨端同步、外部备份及资产注册留在后续候选任务中。见[项目状态](docs/STATUS.md)。

## 0. 启动时的基线与验收缺口

| 阻塞 | 解除条件 |
|---|---|
| W03 真实远程分类已测 | 40/40 条合成样本获得有效模型建议，详见[逐条结果](sandbox/holdout_remote_trial.json)。 |
| 分类质量未达标 | 领域完全命中率 60%，micro-F1 0.809。目标分别为 ≥90%、≥0.85。使用独立开发集改进领域选择，再做独立复测。 |
| 桌面 GUI 尚待补验 | 原生登记、定位审核和批准后跳转已实测通过。待补 Bases 次级视图、工具栏组合及异常审核分支。 |
| 人工操作时长未测 | 桌面试用观察项。本轮三项里程碑单独验收。 |

## 1. 候选任务（按依赖排序）

| 任务 | 范围 | 门禁 |
|---|---|---|
| P2-A 远程分类调优 | 若 W03 实测仍不达 90%，扩充主题词表或改进 prompt；**不**用留出集调参，另建开发集 | 留出集指标达标；门禁测试不退化 |
| P2-B 56 条纸面案例转回归 | 已完成领域判定回归集，56 条 R01 与 26 条旧记录去重后为 77 条，另加 6 条合成对照 | 83 条独立输入均已运行并保存[逐条结果](sandbox/phase2_regression_results.json) |
| P2-C 客户端内审核 | **仅在** GUI 走查证明原生交互不达标时，提最小 TS 适配提案 | 不引入社区插件；卸载后 Markdown 仍可读 |
| P2-D 模板自动 UUID | 评估 Templater 或独立捕获工具 | 不引入 AGPL 依赖到核心；移动端可用性另核 |
| P2-E 薄资产注册表 | 合成 Work/Asset/Location 最小闭环，权威 JSON 而非仅 SQLite | 改名/断根/多副本用例；不触碰真实资料 |
| P2-F 真机与同步 | 鸿蒙机型/版本/客户端/目录权限收集；用户批准后单套同步 | 双端文本无丢失；付费与范围单独授权 |
| P2-G 独立备份 | restic 隔离样本 → 恢复演练 | 新目录逐文件 hash；口令离线保管 |

## 2. 明确不做

全盘扫描/迁移、真实旧 Vault 接入、Calibre/Zotero 全量接管、OCR/视频批转录、向量/RAG 全套、NAS/云服务器、网盘实时挂载、常驻后台、付费 Sync、自动删并、生产自写入。

## 3. 安全否决线

正式库写入、私人数据出站、未经批准的工具执行、候选外链接、原文破坏、不可恢复冲突——任一出现立即停止，回退本地手审与普通文本交接。

## 4. 复验命令

```powershell
python -m unittest discover -s tests -v
python tools/lab.py validate
python sandbox/holdout_eval.py            # 本地
python sandbox/holdout_eval.py --send     # 远程（需密钥）
python sandbox/timing_eval.py
python sandbox/verify_lab_delivery.py
git diff --check
```
