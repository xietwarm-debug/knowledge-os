# Obsidian 插件选型 · V0.1

2026-11-27，Windows 工作站上的公开资料核验。**基线选用 0 个社区插件**。新建 Markdown、核心 Templates、Properties、Bases、Search 和 Backlinks 已覆盖输入、待审核列表、领域入口和批准后导航。分类、建议、写入批准和回滚属于项目责任；这些核心功能本身并不提供这套审核协议。真机操作成本是决定是否加插件的依据。

## 社区候选清单

下表按 GitHub 发行 tag 核对版本、发行日期、该 tag 的 `manifest.json` 最低 Obsidian 版本与 `isDesktopOnly`。桌面/移动表示清单允许加载的范围，**全部均未安装、未做移动或组合实测**。日期是上游可见发行记录，不能保证后续维护。各链接指向对应 tag，可直接打开清单和许可证复核。

| 需求 / 项目 | 发行、日期、最低应用版本 | 许可 / 平台声明 | 依赖、边界与本阶段决定 |
|---|---|---|---|
| 快速录入 [QuickAdd](https://github.com/chhoumann/quickadd/tree/2.33.3) | 2.33.3 · 2026-11-17 · ≥1.13.0 | MIT · 桌面/移动 | Capture 可在未打开目标笔记时追加文本，也有模板、宏、JS 和可选联网 AI。只有原生录入达不到 10 秒目标才试纯本地单条新建；避免多端向同一收件箱文件追加。 |
| 高级模板 [Templater](https://github.com/SilentVoid13/Templater/tree/2.27.0) | 2.27.0 · 2026-11-09 · ≥1.13.0 | AGPL-3.0 · 桌面/移动 | 模板支持 JS 和系统命令。外来模板和自动新建触发器扩大执行与并发写入范围；本期用静态核心模板。各端系统命令能力须单独测。 |
| 元数据格式化 [Linter](https://github.com/platers/obsidian-linter/tree/1.35.0) | 1.35.0 · 2026-10-31 · ≥1.14.4 | MIT · 桌面/移动 | 对 Markdown/YAML 应用格式化规则，引起无语义变化的正文散列或同步差异。本期只校验，不全库改写。 |
| 属性查询 [Dataview](https://github.com/blacksmithgu/obsidian-dataview/tree/0.5.70) | 0.5.70 · 2025-04-07 · ≥0.13.11 | MIT · 桌面/移动 | 有 DQL、JS 查询和库内索引。Bases 能表达审核/领域视图；有跨笔记统计需求再验证 DQL；JS 查询涉及执行代码。 |
| 语义近邻 [Smart Connections](https://github.com/brianpetro/obsidian-smart-connections/tree/4.7.2) | 4.7.2 · 2026-08-06 · ≥1.8.7 | Smart Plugins License Agreement（自定义）· 桌面/移动 | 上游描述本地嵌入与相似笔记视图。模型、索引占用、首建时间、网络端点和授权均需按配置复验；相似性不能证明关系成立。仅作比较，独立许可审查后再谈代码复用。 |
| 分类 [Auto Classifier](https://github.com/HyeonseoNam/auto-classifier/tree/1.3.0) | 1.3.0 · 2025-07-10 · ≥1.1.1 | MIT · 桌面/移动 | 可按标签清单和选定内容经兼容端点或 Jina 分类。正文或 frontmatter 可进入请求；无本项目的稳定 ID/原文校验/逐项审核证明。仅参考交互。 |
| 字面链接 [Autolink](https://github.com/NellowTCS/Obsidian-AutoLink/tree/1.1.0) | 1.1.0 · 2026-11-11 · ≥0.15.0 | MIT · 桌面/移动 | 输入时按笔记标题提示或插入链接。与原文保护冲突，且同名实体需依据 ID 消歧；保留核心 Backlinks 人工检查。 |
| PDF 批注 [PDF++](https://github.com/RyotaUshio/obsidian-pdf-plus/tree/0.40.31) | 0.40.31 · 2025-08-30 · ≥1.5.8 | MIT · 桌面/移动 | 扩展内置 PDF 阅读器，可把旁注保存在 Markdown。不能据此认定库外巨型 PDF 在手机可用；延后至文献工作流，在副本测试选择/写回。 |
| 文献导入 [Zotero Integration](https://github.com/mgmeyers/obsidian-zotero-integration/tree/3.2.1) | 3.2.1 · 2024-08-11 · ≥1.1.1 | GPL v3 文本 · 仅桌面 | 依赖 Zotero 与 Better BibTeX，导入引用、注释和笔记。导入前验证所用 Zotero/BBT 版本，区分重新导入区和用户理解区。手机只读普通来源笔记。 |
| Git 版本工具 [Git](https://github.com/Vinzent03/obsidian-git/tree/2.44.0) | 2.44.0 · 2026-11-23 · ≥1.13.0 | MIT · 桌面/移动 | 桌面使用 Git；上游明确移动支持属实验性。远端带来私密文件和历史外发风险，不能承担本项目手机同步/独立备份。 |

鸿蒙手机的型号、系统版本及可用环境待确认。表中的移动标志只反映 Obsidian 插件清单。Obsidian 官方移动发行列表列出 iOS 和 Android APK；本次未取得鸿蒙原生客户端发行证据。即使早期鸿蒙可运行 Android 应用，或 NEXT/5+ 的第三方容器可启动某个 APK，仍需分别实测实验库读写、离线保存、导出与同步。[官方下载](https://obsidian.md/download) · [华为安装说明](https://consumer.huawei.com/cn/support/content/zh-cn16061787/)

## 加入或撤回的判据

1. 仅在用户批准的独立实验库，用同一组离线新建、重名、同刻捕获、重启和冲突样例，对比原生与一个候选。记录设备、应用/安装器、插件 tag、设置、每次捕获时间及实际写到哪些文件。打开普通 Markdown 确认卸载后可读。不要把插件清单中的移动标志作为实测。
2. 对公开/合成文本测试网络与写入。未知外连、正文改写、后台批量操作、跨端丢失任一出现，即撤回该候选、恢复副本，用原生路径完成任务。Restricted mode 为默认状态，社区代码继承宿主权限。[官方插件安全模型](https://obsidian.md/help/plugin-security)
3. 按用户任务计时后决定 QuickAdd；按同义词漏召回的盲测结果决定检索升级；按明确的文献导入量决定 Zotero Integration。不得只按发布日期、星数或插件数量决策。同步选型与恢复演练另见 [R08](research/R08-safety.md)，核心能力及 API 证据见 [R03](research/R03-obsidian.md)。
