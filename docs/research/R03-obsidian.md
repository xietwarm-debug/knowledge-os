# R03 · Obsidian 核心能力与扩展边界

2026-11-27，Codex 原生子代理核查官方帮助、公开 API 类型、插件发行清单及许可。文档选型已完成；未在实验库/用户手机安装或运行候选插件。

| 核心能力 | 项目映射 | 限制 / 验证依据 |
|---|---|---|
| Markdown / Properties | 顶层文本、列表、日期分别存稳定 ID、领域、日期；同名属性在全库使用同一类型 | UI 不支持嵌套属性编辑。复杂候选和理由由独立建议记录承载。[Properties](https://obsidian.md/help/properties) |
| Templates | 插入统一标题、日期和原始记录区；默认无需先选分类 | 核心变量包括 title/date/time；模板本身不能保证 ID 跨设备唯一或自动触发审核。[Templates](https://obsidian.md/help/plugins/templates) |
| Bases | 同一笔记可以出现在待审核、时间流和多个领域视图；以属性过滤，独立保存视图定义 | 数据在笔记中，行编辑会写笔记，故审核视图不暴露原文编辑列。按文件和属性过滤的语法有官方定义。[Bases](https://obsidian.md/help/bases) · [语法](https://obsidian.md/help/bases/syntax) |
| Search | 人工复查相似标题、别名、属性和上下文 | 全文对象为笔记与 Canvas；PDF 或视频转写须另行取得文本。没有证据说明原生搜索是稳定的公开程序化排序接口。[Search](https://obsidian.md/help/plugins/search) |
| Backlinks | 区分已有链接与未链提及，给出回看来源的入口 | 字面提及只提供候选，关系理由与实际目标存在性要另外检查。[Backlinks](https://obsidian.md/help/plugins/backlinks) |
| Canvas | 课题成熟后在一张画布整理假设与证据 | JSON Canvas 为独立文件；纯文本卡片不会出现在 Backlinks 中，关键结论先建稳定实体笔记。[Canvas](https://obsidian.md/help/plugins/canvas) |
| File recovery / Sync | 前者做局部撤回辅助；后者可在批准后运送已保存文件 | 独立备份和跨端冲突处理仍需设计。[备份](https://obsidian.md/help/backup) · [同步](https://obsidian.md/help/sync) |
| 官方 CLI | 支持桌面交互、读写和 Bases 查询；可用作未来实验室走查 | 官方安装步骤建议 installer 1.12.7+，需开启并注册 CLI，依赖运行中的应用，首次命令可启动它；未调用，避免隐式指向当前真实库。[CLI](https://obsidian.md/help/cli) |

### 官方 API 核验

访问 npm 的 `obsidian` 包元数据，返回 **1.14.4 / MIT**（类型包）；检查官方仓库公开类型声明确有 `Vault.getMarkdownFiles()`、`MetadataCache.getFirstLinkpathDest(linkpath, sourcePath)`、`Vault.process(file, fn)`、`FileManager.processFrontMatter(file, fn)`。前两项可分别枚举实际 Markdown 和解析路径；解析成功仍须核对目标稳定 ID，重名和重命名可能改变解析结果。后两项为候选写入途径，不能保证跨设备事务。在批准动作中复核原文 hash；比对失败即保存待重审建议，保留双端文本。[类型声明（npm 1.14.4 对应上游标签）](https://github.com/obsidianmd/obsidian-api/blob/1.14.4/obsidian.d.ts) · [包版本](https://registry.npmjs.org/obsidian/1.14.4)。2026-11-27 访问；类型包版本不替代客户端内部 API 版本实测

### 决定与验收

用户手机为鸿蒙 OS，版本未知。官方移动下载页仅列 iOS 和 Android，未找到官方 HarmonyOS 原生包。本机如果是具有 Android 应用环境的早期鸿蒙，先验证 Android 客户端能打开独立目录；NEXT/5+ 按华为描述需逐应用核实原生适配或兼容服务。应用能启动也不代表库路径可导出、重启后数据保留或插件可用。[Obsidian 下载](https://obsidian.md/download) · [Android 存储选项](https://obsidian.md/help/android) · [华为支持](https://consumer.huawei.com/cn/support/content/zh-cn16061787/)

维持零社区插件基线。模板可插入普通文本，Bases 可组织视图，两者均缺少候选校验与审核提交语义；最小的新增逻辑限定在这两处，推荐先在合成数据上运行小工具。新开插件开发的前提是原生工作流或独立工具已测得具体障碍。十个候选的版本、许可、平台和拒用条件见[选型矩阵](../PLUGIN_SELECTION.md)。

独立实验库走查应覆盖手机断网新建、桌面出现待审核记录、同 ID 重命名、同名两目标、冲突副本及关闭全部社区插件后打开结果。预期所有批准的链接都解析回同一个稳定 ID，注销插件后原文和已确认关系仍可读。桌面/手机版本、真实耗时、真实插件兼容性本阶段均无测量值。
