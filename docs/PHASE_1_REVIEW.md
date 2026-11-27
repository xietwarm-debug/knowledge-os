# Phase 1 评审 · 独立实验版

日期：2026-11-27。状态：**独立实验版桌面闭环已实现并有真实文件/CLI 证据；GUI、鸿蒙和生产条件未通过，未获准进入 Phase 2。**

## 可体验交付

`Knowledge-OS-Lab/` 是实际完整实验库，不是代码占位。使用 [LAB_GUIDE](LAB_GUIDE.md) 手动在 Obsidian 打开，保持 Restricted Mode。库内有 `START-HERE.md`、灵感宇宙、审核中心、十二领域世界地图、八个合成主题、八篇概念卡、一个合成来源卡、Bases 视图、模板和三份真实审批示例（旧 V1 只读兼容、新 V2 完整生命周期、提议绑定流程）。

`vault-lab-template/` 是可重建模板，`services/lab_content.py` 为权威生成器；`tools/lab.py init` 仅创建名为 `Knowledge-OS-Lab` 的空目标，拒绝覆盖非空库。曾停止一个并发内容包并以主控构建器统一模板，未继承其不存在的回执。

## 已完成工作包

| 包 | 实际实现与证据 | 限制 |
|---|---|---|
| W01 | Schema V1、稳定 UUIDv4、十二域、八主题、主题白名单和独立库；`validate` 通过 | 仅 JSON 兼容的扁平 YAML 子集，不能处理任意旧库 |
| W02 | 单文件捕获、pending 队列、非空/大小/库名限制 | 手机与同步未做 |
| W03 | 本地规则分类，原文/候选/词典/隐私快照，严格提议；`--send` 有意拒绝自由 Vault 内容 | 远程 AI 仍仅 Phase 0 合成 benchmark；不是任意内容云端自动分类 |
| W04 | 真实候选 ID、受控主题、触发词、负向语境、最多三领域与五链接 | 无向量/RAG；负向语境抑制不推断新领域，允许弃权 |
| W05 | Obsidian 可读建议 Markdown、显式 `--yes`、部分链接批准/拒绝、不可变回执、幂等重放 | 无客户端内按钮，无独立撤销命令 |
| W06 | 完整交付库 ZIP 恢复到隔离目录，66 文件哈希全部一致 | 不等于 restic/HDD/网盘灾备、双端同步或手机回显 |

### 实际审核示例

在交付库执行 `capture → propose → review --yes → recover → validate`，创建合成记录 `47606aa6-3d42-4422-be14-be13b5bf4052`。建议领域 D07、主题 T-0006、真实候选 `272b8da7-f6a4-4e96-acb2-869e92df1ade`（现金流），批准回执 `04196850-ad31-4e8f-a39b-bca3685902a3`。恢复检查 `already_applied=1`、无孤儿回执。新版回执 V2 示例为 `a78d23aa-12f1-409e-b153-c30b73a7e931`，分类 D05/D07、主题 T-0003、真实候选 `ff864614-3304-4483-b499-4ecc1453e517`，回执 `37920ccc-d22d-4ae2-9683-a84201b64833`。提议绑定示例为 `673bfba2-c588-4fd4-ba90-9b2326eeb04e`，提议 `f1d7bbec-3110-4439-aec6-a65b540583a3`，回执 `b6f8dcf4-4ef6-4c18-a4ef-66b5e50d8ceb`：不带 `--proposal` 被拒绝，带正确 ID 才批准。恢复显示三份回执均已应用、无孤儿、无失效。相同输入重生成保持 proposal ID；相同回执重放不重复链接。

## 验证结果

| 命令 | 结果 |
|---|---|
| `python -m unittest discover -s tests -v` | **50/50 通过**，含 Phase 0 网关/审计及 Phase 1 磁盘闭环 |
| `python tools/lab.py validate` | 9 篇索引候选/来源、12 域、0 社区插件，通过 |
| `python sandbox/verify_lab_delivery.py` | 66 个实验库文件，3 份回执，隔离 ZIP 恢复 SHA-256 相等 |
| `git diff --check` | 自生成文件通过；用户提供的 `G02_AI_KNOWLEDGE_DISCOVERY.md` 原稿含列表缩进行空白，为保持外部研究输入原样未改动，检查时排除该文件 |

测试覆盖原文不变、源修改/候选修改/隐私修改拒绝、部分批准、拒绝理由、非法 ID、无批准拒绝、无候选弃权、冷链误连抑制、触发词召回、未知主题/超限拒绝、重复批准拒绝、历史回执防覆盖、回执恢复/幂等、非空目录覆盖拒绝。独立审计提出的主题白名单、完整源快照、重复回执、异常标题和并发竞争均已修复：写前再验证文档，回执 V2 固化提议与状态，库级 Windows 互斥锁保护提议/批准/恢复，临时文件名唯一。第二轮复核的三个非阻断缺陷也已修复并有回归测试：恢复逐条隔离并把失效回执标记为 stale；提议生成加锁且已消费提议不会被重新提议覆盖回 pending；批准必须回传读过的 `proposal_id`，避免批准未读内容。第二轮独立静态复核对覆盖原文、重复发布、旧回执覆盖、死锁四类风险的结论为“未发现阻断问题”。早期 frontmatter、UUID、YAML 列表和目录分类错误均被测试发现后修复，不把历史失败隐藏为一次成功。

## Gemini 报告纳入

原报告保留在 `R01_WORLD_KNOWLEDGE_TAXONOMY.md` 和 `R04_DIGITAL_LIBRARY_ARCHITECTURE.md`；整合审阅在 `research/GEMINI_INTEGRATION.md`。采用十二域边界、五维主题、别名/触发词分离、弃权、薄资产身份和独立备份原则。56/56 纸面覆盖、GPU 吞吐、混合检索及兼容性没有被当作实测。向量/OCR/Whisper/restic 自动化和付费同步延后。

工作区另有两份本轮期间出现、但用户未在指令中点名的研究输入：`G01_UX_DESIGN_RESEARCH.md`（交互与视觉设计，约 100 KB）和 `G02_AI_KNOWLEDGE_DISCOVERY.md`（AI 知识发现引擎，约 190 KB）。二者均声明为纯研究、不修改工程。本轮**未据其改动实现**，原样保留并登记为 Phase 2 待整合输入；其中任何性能、准确率或兼容性声称在独立核验前不继承。

## 未通过与交接条件

1. **GUI 未验收：** 本机 Obsidian 为 1.15.1（installer 1.13.7），但 CLI 指定实验 vault 未注册且回退到已有活动库；识别后停止该路径的查询/写入。URI/路径启动也未完成登记。需用户手动打开实验库并走查 Bases/Properties/Backlinks，不能声称 GUI 通过。
2. **手机、同步、付费和真实迁移未执行。** 当前仅独立桌面实验，不是生产系统。
3. **执行书缺失：** 工作区没有 `KNOWLEDGE_OS_PHASE_1_EXECUTION.md`，详见 [PHASE_1_EXECUTION_STATUS](PHASE_1_EXECUTION_STATUS.md)。如出现须重新校准，不可假定其额外要求已完成。
4. 本地规则只覆盖有限合成案例，无真实质量准确率；AI 对抗与留出评测仍需独立样本。
5. 未实现独立撤销、GUI 审批、批量队列和完整资产登记；详见 [PHASE_2_HANDOFF](PHASE_2_HANDOFF.md)。

**结论：可提交用户进行实际体验；不应把“可手动打开的完整 Vault”升级为“已自动实测 GUI 的生产可用系统”。**
