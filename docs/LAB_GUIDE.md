# Knowledge OS 实验库使用指南

## 打开与体验

交付库是工程根目录的 `Knowledge-OS-Lab`。在 Obsidian 选择“打开其他库 → 打开本地仓库”，手动选择此目录。不要选择已有正式库。若安全提示出现，仅对实验库继续；保持 Restricted Mode，不安装社区插件。

从 `START-HERE.md` 进入：

- **灵感宇宙**：查看三条预置合成记录、捕获时间与状态。
- **审核中心**：阅读操作步骤及待审队列。
- **世界地图**：进入 D01–D12，查看同一笔记的多领域入口。
- **数字图书馆**：查看合成的 work/asset/location 分工，无真实原件。
- **Notes/**：打开现金流、能源经济学、AI、游戏设计、冷链物流等概念卡。

`.base` 文件也可直接在 Obsidian 打开；如果嵌入视图不显示，可检查核心 Bases 是否启用。这是桌面客户端走查项，不在脚本中虚报通过。

## 完整审核闭环

在工程根目录 PowerShell：

```powershell
# 每次实验先校验库名、Schema 和主题白名单
python tools/lab.py validate

# 捕获；默认 private，即使 synthetic 也只用本地规则
python tools/lab.py capture --text "为什么一家店盈利却没钱发工资？" --privacy synthetic
# 记下输出 note_id

# 生成候选、领域、主题与链接建议，写入 Reviews/<UUID>.json 和可直接打开的 .md
python tools/lab.py propose <note_id>
# 记下输出中的 proposal_id，并阅读 .md 建议页里的领域、主题、候选链接与理由

# 批准时必须回传你读过的那个 proposal_id，否则拒绝
python tools/lab.py review <note_id> --proposal <proposal_id> --yes
# 或仅批准一个候选
python tools/lab.py review <note_id> --proposal <proposal_id> --accept <候选UUID> --yes
# 或拒绝全部链接，但保留分类和原文
python tools/lab.py review <note_id> --proposal <proposal_id> --reject-links "语义不准确" --yes
```

`--proposal` 把批准绑定到你实际阅读过的那份提议：如果期间有人重新生成了提议，批准会被拒绝并要求重读，避免批准没看过的内容。同一个提议只能被批准一次；已发布的笔记不会再生成新提议。

批准后生成 `Receipts/<回执UUID>.json`，只修改 frontmatter 中的类型、领域、主题、关系、状态和回执指针；原文字节不变。**自动批准仅限 synthetic 记录；自由输入默认 private，只能查看本地建议，发布需后续单独设计的人审流程。**通过世界地图或候选笔记的 Backlinks 回看关系。

```powershell
python tools/lab.py recover  # 重放未应用的回执；因源/候选/后续审批已变化而失效的回执会被标记为 stale，不写入
python tools/lab.py validate
```

## 可验证的失败行为

- 修改原文、候选或隐私级别后再批准旧建议：拒绝，不覆盖。
- 不带 `--yes`，或 `--proposal` 与当前提议不一致：拒绝。
- 同一提议重复批准、已发布笔记再次提议：拒绝 / 报告 `already_published`。
- 历史回执遇到笔记已有更新的审批：拒绝覆盖，恢复时标记为 stale，不阻断其余回执。
- 非实验库名称、路径穿越、非法 UUID/主题/领域、主题超过 5 个：拒绝。
- `propose --send`：有意禁用。Vault 自由输入不进入远程反代；模型能力另用 Phase 0 合成网关基准。

## 安全与恢复边界

本工具只解析工程生成的扁平 JSON 兼容 YAML 子集，不能用于未知真实 Vault。撤销尚未实现为独立回执命令；当前 `reject-links` 是首次批准时拒绝，不是撤销历史。真实鸿蒙、同步、付费、restic/HDD/网盘备份及生产迁移均未启用。`recover` 是同一实验库内回执恢复，不是灾难备份。
