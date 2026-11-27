# 专项研究 G01：Knowledge OS 产品交互与视觉设计（Product Interaction & Visual Design Architecture）

- **项目名称**：Knowledge OS（基于 Obsidian 的长期个人知识操作系统）
- **报告编号**：G01（`G01_UX_DESIGN_RESEARCH.md`）
- **项目阶段**：Phase 0 预研已完成 → Phase 1 实验版（`Knowledge-OS-Lab`）交互与视觉架构深化
- **日期**：2026-11-27
- **研究者角色**：资深知识管理产品设计师、UX 架构师及 Obsidian 生态专家
- **关联架构基线**：[PROJECT.md](Knowledge-OS-Codex/PROJECT.md) · [ARCHITECTURE_V0.1.md](Knowledge-OS-Codex/docs/ARCHITECTURE_V0.1.md) · [DATA_STANDARD_V0.1.md](Knowledge-OS-Codex/docs/DATA_STANDARD_V0.1.md) · [PLUGIN_SELECTION.md](Knowledge-OS-Codex/docs/PLUGIN_SELECTION.md) · [R01_WORLD_KNOWLEDGE_TAXONOMY.md](R01_WORLD_KNOWLEDGE_TAXONOMY.md) · [R04_DIGITAL_LIBRARY_ARCHITECTURE.md](R04_DIGITAL_LIBRARY_ARCHITECTURE.md) · [R07-ux.md](Knowledge-OS-Codex/docs/research/R07-ux.md)

---

## 0. 设计认识论、核心红线与证据分级

### 0.1 证据与结论分级规范
为确保本报告所有外部案例、技术能力与交互方案具备严格的工程可核查性，全文采用三级标识：
- **[已验证事实 | Verified Fact]**：存在官方帮助文档、开源 GitHub 仓库源码/Release Tag、W3C/IETF 标准或本仓库已通过的沙盒契约测试（如 `Knowledge-OS-Codex/services/vault_core.py` 与 `tools/lab.py`）直接支撑的客观事实。
- **[研究推论 | Research Inference]**：基于人机交互（HCI）认知负荷理论、信息觅食理论（Information Foraging Theory）及多款主流 PKM 产品横向对比得出的逻辑推演。
- **[设计方案 | Design Specification]**：严格遵循 Knowledge OS 约束（Markdown 可移植性、Obsidian 原生优先、零视觉装饰主义、Windows 桌面 + 鸿蒙手机双端协同）制定的具体交互架构与视觉规范。

### 0.2 五大不可妥协的产品设计红线（Design Guardrails）

1. **100% Markdown 数据可移植性（Zero Lock-in）**：
   **[已验证事实]** 依据 `DATA_STANDARD_V0.1.md`，所有核心知识实体均为 UTF-8 纯文本 `<UUID>.md`（单层扁平 YAML Frontmatter + 原始正文）。**[设计方案]** 任何仪表盘、卡片墙、数据库表格或 CSS 布局，在剥离所有主题、CSS Snippets 甚至离开 Obsidian 后，仍须是语义完整、链接可读的标准 Markdown 与 JSON（`.base` / `.canvas` / `Receipts/*.json`）。严禁为了视觉排版在笔记正文中注入大量私有 HTML `<div>` 嵌套或破坏正文 `input_hash`（SHA-256）的装饰代码块。
2. **原生功能与成熟方案优先（Core-First, Controlled Plugins）**：
   **[已验证事实]** Obsidian 原生已内置 **Properties**（属性）、**Bases**（原生数据库视图，支持 `table` 与 `cards` 视图、公式与汇总）、**Canvas**（符合 JSON Canvas 1.0 规范的白板）、**Workspaces**（工作区布局保存）、**Quick Switcher**、**Search** 与 **Backlinks**。**[设计方案]** Phase 1 维持 **0 社区插件强制依赖基线**；所有高阶视觉体验优先通过 **原生 `.base` 视图 + 原生 Callouts + 轻量模块化 CSS Snippets（`< 200 行`）** 实现。社区插件仅作为经过独立实验库实测后的“可选体验加速器（Progressive Enhancers）”。
3. **功能主义视觉哲学（Functional Clarity over Visual Bloat）**：
   **[设计方案]** **绝不以增加视觉装饰代替改善使用体验**。拒绝 Obsidian 社区常见的“伪 Notion 化装修陷阱”（如巨幅 Banner 头图、天气/时钟挂件、进度条动画、花哨渐变背景、无意义的全局球形关系图谱）。一切视觉元素（色彩、字号、徽章、卡片边框）必须承载明确的**认知与状态语义**（例如：区分 `unverified` 未核实假设与 `supported` 已核实事实、区分“本人原话”与“AI 派生提议”）。
4. **Windows 桌面与鸿蒙（HarmonyOS）手机的不对称协同与诚实声明**：
   **[已验证事实]** 依据 `R03-obsidian.md` 与 `R08-safety.md`，Obsidian 官方仅发布 Windows/macOS/Linux 桌面版及 iOS/Android 移动版，**官方未发布 HarmonyOS NEXT 原生客户端**。**[设计方案]** 桌面端（Windows + RTX 5070 Ti）是**唯一重度知识合成、AI 批处理生成与发布写入端**；手机端（鸿蒙 OS）聚焦于**10 秒极速捕获、已批准知识浏览与随时问答回看**。**在未获用户具体鸿蒙机型、系统版本（HarmonyOS 4.x 兼容层 vs HarmonyOS NEXT/5.0+ 容器环境）及真机实测前，本报告绝不宣称任何移动端插件、快捷指令或双向同步已在鸿蒙上验证通过**，并内置完整的“三级渐进降级交互方案”。
5. **非侵入式设计**：
   本报告提供可直接复用的 `.base` 视图配置、CSS Snippets 源码、Markdown 仪表盘源码与 Python/CLI 交互协议，**不修改当前工程任何既有代码**。

---

## 1. 深度调研一：Obsidian 优秀 Vault、主题、CSS Snippets、Bases、Canvas 与交互插件

**[已验证事实]** Obsidian 的生态演进经历了从“早期依赖 DataviewJS + 复杂 HTML 拼凑仪表盘（2021–2023）”到“原生 Properties + 原生 Bases（`.base`）+ 模块化 CSS（2024–2026）”的范式转移。以下对经过社区长期检验的标杆成果进行解构：

### 1.1 标杆 Obsidian Vault 架构深度剖析

| 标杆 Vault / 体系 | 作者与官方来源 | 核心信息架构与交互机制 | 优势与局限评估 | Knowledge OS 借鉴与转化策略 |
|---|---|---|---|---|
| **Kepano's Vault**<br>*(Steph Ango 个人库范式)* | Steph Ango (Obsidian CEO)<br>[stephango.com/vault](https://stephango.com/vault)<br>[kepano/kepano-obsidian](https://github.com/kepano/kepano-obsidian) | **极简扁平 + 属性驱动分类**：<br>1. 根目录几乎不设深层学科文件夹，笔记主存放在扁平目录；<br>2. 用 `categories` 属性指向复数形式的概念总览页（如 `[[Concepts]]`、`[[People]]`）；<br>3. 配合原生 **Bases** 自动在总览页聚合所有属于该类别的笔记，彻底告别手动维护目录。 | **优势**：零文件夹层级焦虑，完全贴合 Obsidian 原生 Bases 与 Properties，具备 20 年以上的数据长寿性。<br>**局限**：纯扁平对跨 12 大学科领域与数万条外部资料的区分度不足。 | **【核心采纳】**<br>采用其“笔记扁平存放（`Inbox/<UUID>.md`、`Notes/<UUID>.md`、`Sources/<UUID>.md`）+ 顶层领域入口页（`World/D01..D12.md`）内嵌 `.base` 动态视图”的架构。 |
| **Dashboard++** | TfTHacker<br>[TfTHacker/DashboardPlusPlus](https://github.com/TfTHacker/DashboardPlusPlus) | **纯文本列表 + CSS 网格化**：<br>受早期 Yahoo 目录与维基百科专题首页启发，仅用标准 Markdown 无序列表（`- **标题**` + 子列表）配合一个轻量 CSS Snippet（`dashboard.css`），将普通阅读视图渲染为多列高密度导航看板。 | **优势**：100% 纯 Markdown，不依赖任何 JavaScript 插件，渲染速度极快（0ms 延迟），卸载 CSS 后仍是整洁的大纲列表。<br>**局限**：静态列表需手动维护链接，不适合动态变化的待审队列。 | **【核心采纳】**<br>用于**桌面首页顶层工作台入口区**与**十二领域世界地图的固定导航头部**。通过 `cssclasses: [kos-dashboard]` 将纯 Markdown 列表直接渲染为响应式网格卡片。 |
| **LYT Kit (Linking Your Thinking) / Ideaverse** | Nick Milo<br>[linkingyourthinking.com](https://www.linkingyourthinking.com/)<br>[Obsidian Forum 原文](https://forum.obsidian.md/t/a-step-by-step-process-for-thinking-with-multiple-notes-in-markdown/1944) | **Home → MOCs（内容地图）→ 原子笔记三级跳板**：<br>强调“心理涌现点（Mental Squeeze Point）”，当零散笔记积累到一定密度时，建立带有导读语、核心争论点与结构化分组的 MOC 页面，而非冷冰冰的自动列表。 | **优势**：解决了“自动查询列表只有文件名、没有认知脉络”的问题。<br>**局限**：纯手工维护 MOC 负担极重，且许多用户陷入“先建几十个空 MOC”的形式主义。 | **【融合改良】**<br>在十二领域页（`D01`–`D12`）与核心主题页采用**“上层 3 行人工导读（核心问题与跨学科交汇点）+ 下层原生 `.base` 自动聚合表”**的混合模式（Hybrid MOC）。 |

### 1.2 优秀社区主题（Community Themes）选型评估

| 主题名称 | GitHub 仓库与许可证 | 核心视觉与工程特性 | 风险与性能评估 | Knowledge OS 选型建议 |
|---|---|---|---|---|
| **Default Theme**<br>*(Obsidian 官方默认主题)* | 官方内置（随客户端更新） | 严格遵循 Obsidian CSS 变量规范（`--background-primary`、`--text-normal`、`--interactive-accent` 等），对原生 Bases、Properties、Canvas 的新特性零延迟兼容。 | **零风险**：无第三方 CSS 破坏原生组件布局的隐患，移动端帧率最高。 | **【V0.1/Phase 1 基准底盘】**<br>所有自定义 CSS Snippets 均以官方默认主题的 CSS 变量为基准编写，确保开箱即用。 |
| **Minimal** | [kepano/obsidian-minimal](https://github.com/kepano/obsidian-minimal)<br>`MIT` | 由 Obsidian CEO 亲自维护；提供高对比度排版、无干扰模式、原生支持 `cards` 类名将表格转为卡片网格、支持 `cssclasses` 控制页面宽度（`wide`、`max`）。 | 维护极度稳定；完整功能需配合 `Style Settings` 或 `Minimal Theme Settings` 插件，但纯主题 CSS 本身即可独立工作。 | **【首选推荐社区主题】**<br>克制、现代、高信息密度，完美契合“不以装饰代替体验”的原则。 |
| **AnuPpuccin** | [AnubisNekhet/AnuPpuccin](https://github.com/AnubisNekhet/AnuPpuccin)<br>`GPL-3.0` | 融合 Catppuccin 柔和护眼色板，内置丰富 Callouts 样式、彩虹文件夹/标签及每篇笔记独立的 `cssclasses` 布局控制。 | 样式规则较重，部分装饰性特性（如彩虹目录）与“弱化文件夹”目标相悖。 | **【参考其色板与 Callout 设计】**<br>提取其高可读性的语义色板思想用于区分知识状态，不整体引入花哨装饰。 |
| **ITS Theme** | [SlRvb/Obsidian--ITS-Theme](https://github.com/SlRvb/Obsidian--ITS-Theme)<br>`GPL-3.0` | 高密度知识百科风格，内置右侧浮动信息框（Infobox，类似维基百科词条侧栏）、多列 Callout 与方角高信息密度排版。 | CSS 体积庞大，对原生组件改动较深。 | **【参考其 Infobox 词条侧栏布局】**<br>借鉴其将概念元数据/跨领域归属收敛在右上角紧凑区域的视觉模式。 |

### 1.3 模块化 CSS Snippets 调研与工程化应用

**[已验证事实]** 相比安装庞大的第三方主题或插件，直接放入 `.obsidian/snippets/` 的轻量 CSS Snippets 具有**零 JS 执行风险、零网络权限、跨端毫秒级加载、随时可开关**的巨大优势。
- **标杆项目**：**Modular CSS Layout (MCL)**（[efemkay/obsidian-modular-css-layout](https://github.com/efemkay/obsidian-modular-css-layout)，`MIT`）。
- **核心机制剖析**：
  1. 利用 Obsidian 原生 Callout 语法（如 `> [!multi-column]`）结合 CSS Flexbox / CSS Grid，将相邻的 Callout 块并排渲染为响应式多列面板或卡片网格；
  2. 利用笔记 Frontmatter 中的 `cssclasses` 属性（如 `cssclasses: [wide-page, kos-dashboard]`），仅针对特定仪表盘页面放宽阅读行宽（解除默认 700px 限制至 1200px+），而普通概念笔记依然保持 65–75 字符的最佳沉浸阅读宽度。

### 1.4 原生 Bases 数据库视图（`.base`）与 Canvas 白板深度评估

1. **Obsidian 原生 Bases（`table` 与 `cards` 双视图引擎）**：
   **[已验证事实]** 依据 [Obsidian Bases 官方文档](https://help.obsidian.md/bases) 与 [Bases Syntax](https://help.obsidian.md/bases/syntax)，原生 `.base` 文件采用标准 YAML/JSON 结构，直接基于本地 MetadataCache 进行毫秒级过滤与渲染：
   - **`type: table`（高密度表格视图）**：支持按属性分组（`groupBy`）、多字段排序（`order`）、列汇总统计（`summaries`）与公式计算（`formulas`）。非常适合**审核中心队列**、**数字图书馆资产检索表**和**十二领域主索引**。
   - **`type: cards`（原生卡片流视图）**：将匹配笔记渲染为响应式卡片网格（Gallery/Card Grid），直接展示笔记标题、核心属性徽章（如 `type`、`domains`、`verification`、`ai_status`）。**这意味着在 Phase 1 无需安装任何第三方卡片插件或编写复杂 DataviewJS，仅需在 `灵感宇宙.base` 中声明一个 `type: cards` 视图，即可原生获得卡片浏览体验！**
   - **安全红线（来自 R03）**：在 Bases 视图中直接修改单元格会直接改写笔记 YAML。因此，**对于受 SHA-256 保护或需走审批回执的字段（如 `ai_status`、`related`、`verification`），在 Bases 中仅作只读展示与跳转入口，正式审批通过桌面端受控审批工作流写入回执**。
2. **Obsidian 原生 Canvas（JSON Canvas 1.0）**：
   **[已验证事实]** `.canvas` 文件遵循开源 [JSON Canvas 1.0 规范](https://jsoncanvas.org/)（[obsidianmd/jsoncanvas](https://github.com/obsidianmd/jsoncanvas)，`MIT`），由 `nodes`（支持 `file` 引用库内笔记、`text` 纯文本卡、`link` 外部链接、`group` 分组框）和 `edges`（带方向与 `label` 标签的连线）组成。
   - **UX 边界与铁律**：Canvas 上的纯文本卡片（`type: "text"`）**不会进入 Obsidian 的 Backlinks 索引，也没有本项目的 UUIDv4 身份**。因此，我们在交互规范中强制规定：**Canvas 仅作为“空间思考桌面（Spatial Workbench）”——用户拖入 Canvas 的核心节点必须是已存在的 `<UUID>.md` 文件节点（`type: "file"`），或者在思考成熟后一键转化为正式 `.md` 笔记**。

### 1.5 关键交互插件评估（零插件基线 vs 渐进增强层）

**[已验证事实]** 对照 `PLUGIN_SELECTION.md`，我们将社区交互插件严格划分为**“V0.1 核心原生替代方案”**与**“Phase 1+ 经实测后可按需开启的渐进增强插件”**：

| 交互场景 | 候选社区插件（附仓库与许可） | 核心交互价值 | 潜在风险与平台限制 | Knowledge OS 架构决策 |
|---|---|---|---|---|
| **启动自动打开首页** | **Homepage**<br>[mirnovov/obsidian-homepage](https://github.com/mirnovov/obsidian-homepage) (`MIT`) | 启动 Obsidian 或新建标签页时自动固定打开桌面首页或手机端快速捕获页（支持桌面/移动分别指定不同首页）。 | 纯 UI 路由控制，不改写笔记正文；但鸿蒙端未实测。 | **【V0.1 原生替代 → Phase 1+ 可选】**<br>V0.1 直接使用原生 **Pin Tab（固定首页标签页）+ Workspaces（核心工作区插件）** 实现零插件首页驻留。 |
| **模糊全文搜索** | **Omnisearch**<br>[scambier/obsidian-omnisearch](https://github.com/scambier/obsidian-omnisearch) (`GPL-3.0`) | 提供类似 Spotlight 的单框即时 BM25 模糊搜索、拼音/错别字容错及高亮预览。 | 在大库中维护独立 IndexedDB 缓存，增加移动端启动内存开销。 | **【V0.1 原生 Search + Switcher → 库外由本地 SQLite FTS5 承担】**<br>库内用原生 `Ctrl+O`（支持 `aliases` 检索）与 `Ctrl+Shift+F`；跨库外 TB 级资料用本工程 Python + SQLite FTS5 引擎。 |
| **无跳转悬浮审阅** | **Hover Editor**<br>[nothingislost/obsidian-hover-editor](https://github.com/nothingislost/obsidian-hover-editor) (`MIT`) | 将原生 `Ctrl+Hover` 页面预览升级为可交互、可固定、可编辑的浮动小窗。 | 仅适合桌面端大屏操作，移动端触屏体验受限。 | **【V0.1 原生 Page Preview + 分屏】**<br>原生核心插件 **Page Preview（页面预览）** 已支持悬停阅读候选笔记全文，无需安装插件即可在审核中心悬停核对候选目标。 |
| **快速导航增强** | **Switcher++**<br>[darlal/obsidian-switcher-plus](https://github.com/darlal/obsidian-switcher-plus) (`MIT`) | 在快速切换器中直接按标题段落（Headings）、符号、书签、工作区与关联笔记跳转。 | 仅作命令面板增强，不污染数据。 | **【Phase 1+ 桌面可选加速器】**<br>对数据完全只读，重度键盘用户可在桌面端独立开启。 |

---

## 2. 深度调研二：七大标杆 PKM 产品交互范式拆解与本土化转译

**[研究推论]** 优秀的知识操作系统不应是功能模块的堆砌，而应解决知识生命周期不同阶段的**认知摩擦（Cognitive Friction）**。我们深度拆解 7 款行业标杆产品的核心交互机制，并将其**在不牺牲 Markdown 可移植性的前提下**转译为 Knowledge OS 的原生设计模式：

```mermaid
flowchart LR
    subgraph Benchmark["七大标杆 PKM 核心交互基因"]
        H["1. Heptabase<br/>白板空间聚类 + PDF双栏摘录"]
        T["2. Tana<br/>Supertags 模式注入 + 每日流"]
        C["3. Capacities<br/>强类型对象工作台 + 卡片墙"]
        A["4. Anytype<br/>对象-关系-集合 + 本地优先"]
        N["5. Notion<br/>主数据库多视图切换 + Callout"]
        L["6. Logseq<br/>零摩擦日志流 + 引用上下文"]
        R["7. Readwise<br/>每日回顾队列 + 渐进式消化"]
    end

    subgraph KOS["Knowledge OS 原生可移植转译层 (Obsidian Core + Local Engine)"]
        K1["研究院 Canvas 空间编排<br/>+ 来源笔记精确 Locator"]
        K2["YAML type/domains 扁平契约<br/>+ 灵感宇宙 0 分类捕获"]
        K3["五类知识对象语义徽章<br/>+ 原生 Bases (Table/Cards)"]
        K4["四类受控有向关系 (related)<br/>+ 不可变审批回执 (Receipts)"]
        K5["审核中心与每日再发现队列<br/>(键盘快捷键 / 一键批处理)"]
    end

    H --> K1
    T --> K2
    C --> K3
    A --> K4
    N --> K3
    L --> K2
    R --> K5
```

### 2.1 七大产品核心交互对比与转译矩阵

| 标杆产品 | 官方地址 | 封神交互设计（What Works Brilliantly） | 反模式与教训（What to Avoid） | Knowledge OS 转译实现（基于 Obsidian 原生 + 本地引擎） |
|---|---|---|---|---|
| **1. Heptabase** | [heptabase.com](https://heptabase.com/) | **① 卡片库与白板分屏拖拽**：左侧滑出全库卡片抽屉，将原子卡片拖入右侧白板按空间远近聚类（Spatial Sense-making）；<br>**② PDF/高亮双栏联动**：阅读长文时选中段落直接拖拽生成带溯源锚点的独立卡片；<br>**③ 多白板复用同一卡片**：同一张卡片可出现在多个主题白板中而不复制实体。 | 私有云数据库优先，本地离线 Markdown 导出会丢失空间白板拓扑与块级双链结构。 | **【转译至：个人研究院 & 世界地图】**<br>• 用原生 `.canvas` 承载空间聚类，拖入 `Notes/<UUID>.md` 文件节点（多画布可同时引用同一 `.md` 文件）；<br>• 桌面双栏分屏：左栏打开 `Sources/<UUID>.md`（由 Docling/Zotero 提取带 `locator` 页码锚点的摘录），右栏在概念/研究笔记中引用。 |
| **2. Tana** | [tana.inc](https://tana.inc/) | **① Supertags（超级标签 = 类型 Schema）**：给任意节点打上 `#question` 或 `#concept`，立即自动展开对应的结构化属性槽位；<br>**② 捕获与分类解耦**：一切先在 Daily Node 顺手记下，稍后通过 Supertag 赋予结构并自动流入各类 Live Query 视图。 | 极度复杂的 Schema 配置门槛（“Tana 配置综合症”）；纯大纲节点粒度过碎，长文阅读体验差；纯云端锁定。 | **【转译至：数据规范与灵感宇宙】**<br>• 将 Supertag 思想固化为 Frontmatter 的 `type`（`idea` / `question` / `concept` / `source` / `research`）+ `statement_kind`；<br>• 捕获时统一用默认 `灵感模板.md`（零配置），由桌面 AI 批处理引擎自动推断 `type` 与 `domains` 提议，经批准后自动流入对应 `.base` 视图。 |
| **3. Capacities** | [capacities.io](https://capacities.io/) | **① 强类型对象认知（Object-Oriented PKM）**：彻底隐藏左侧文件夹树，左侧导航栏直接按“对象类型（书籍、概念、问题、人物、灵感想）”组织；<br>**② 优雅的视觉卡片尺度**：提供 Small Chip（行内胶囊）、Card（网格卡片）、Page（完整页面）三级展示密度。 | 自定义对象类型过多时，用户在新建笔记前会陷入“这到底算 Concept 还是 Topic？”的选择瘫痪。 | **【转译至：去文件夹化导航与视觉规范】**<br>• 严格限制为 **5 种核心对象类型**（灵感 `idea`、问题 `question`、概念 `concept`、来源 `source`、研究 `research`），每种配专属色彩与图标徽章；<br>• 用原生 Bases 的 `cards` 视图与 `table` 视图一键切换“卡片墙”与“清单表”。 |
| **4. Anytype** | [anytype.io](https://anytype.io/)<br>[GitHub](https://github.com/anyproto/anytype-ts) | **① Object-Relation-Set（对象-关系-集合）模型**：所有视图都是基于共有 Relation 的动态 Set（集合）；<br>**② 本地优先与端到端加密**：数据 100% 本地落盘，P2P 同步，隐私边界极清晰。 | 底层采用专有 Protobuf / Block 结构，与普通纯文本 Markdown 工具链互操作存在转换层摩擦。 | **【转译至：Bases 集合视图与隐私闸口】**<br>• 每个 `.base` 文件即是一个 Anytype Set（如 `D05.base`、`审核队列.base`）；<br>• 继承其 Local-First 铁律：`privacy: private` 笔记默认 100% 本地规则/本地 GPU 处理，零未授权出站。 |
| **5. Notion** | [notion.so](https://www.notion.so/) | **① 单一数据源 + 多视图选项卡（Tabbed Linked Databases）**：同一个数据库在同一块区域可瞬间切换“按状态看板”、“按领域分组表”、“按时间画廊”；<br>**② 高辨识度 Callout 信息块**：用背景色块与图标清晰锚定页面重点。 | 严重缺乏全局双向链接图谱与本地离线性能；万级条目下 Web 页面滚动与检索显著卡顿；无数用户把时间花在“装修主页”上。 | **【转译至：多视图 `.base` 嵌入与功能性 Callout】**<br>• 在一个 `.base` 文件的 `views` 数组中同时配置 `table`（按领域分组）和 `cards`（按时间卡片流），在 Obsidian 内嵌框左上角直接下拉切换；<br>• 用原生 Callout 严格区分 `> [!quote] 原文证据`、`> [!tip] 我的理解` 与 `> [!warning] AI 待审建议`。 |
| **6. Logseq** | [logseq.com](https://logseq.com/)<br>[GitHub](https://github.com/logseq/logseq) | **① 打开即写（Zero-Decision Entry）**：启动直接聚焦在今日输入区，无需想文件名、无需选目录；<br>**② Linked / Unlinked References 上下文内联预览**：在概念页底部直接带上下文展示所有提及该概念的碎片记录。 | 强制所有内容写成缩进 Bullet 大纲，破坏了标准 Markdown 长文与标题段落的跨工具通用性；大库 Git 同步易冲突。 | **【转译至：10 秒 UUID 捕获与 Backlinks 深化】**<br>• 捕获时系统自动生成 `<UUID>.md`，用户只管写正文原话，避开单一大纲文件多端追加冲突；<br>• 在概念页开启 Obsidian 原生 **Backlinks in Document（文档底部反向链接）**，直接审阅所有关联灵感与未链接提及。 |
| **7. Readwise & Reader** | [readwise.io](https://readwise.io/) | **① Daily Review（每日定量微回顾队列）**：每天只推送 5~10 条历史高亮/笔记，提供“保留/打标/归档/深化”四键极速流（Tinder-like Triage）；<br>**② 全键盘快捷键流（`J/K` 移动，`E` 归档，`T` 打标）**：将枯燥的整理变成每天 2 分钟的心流。 | 纯外部阅读器，与个人深层研究问题和知识输出之间仍隔着一层导出同步。 | **【转译至：审核中心 & 历史灵感再发现】**<br>• 抛弃“大海捞针式手动翻旧笔记”，在桌面首页与灵感宇宙设立**“待审提案队列”**与**“今日再发现（3~5 条历史未深化灵感）”**；<br>• 设计极速批处理与分类分诊台（Triage Bar），将单条审核耗时压缩至 3~5 秒。 |

---

## 3. 核心交互革命：如何彻底弱化传统文件夹操作？

### 3.1 为什么“文件夹树（Folder Tree）”是个人知识库的认知毒药？

**[研究推论]** 在传统操作系统中，文件夹（Directory）是**单位置物理容器（Mono-location Container）**。当用户打开 Obsidian 看到左侧密密麻麻的文件夹树时，会触发三重严重的交互摩擦：
1. **捕获前的“归档瘫痪（Filing Paralysis）”**：写一句“峰谷电价会改变家庭储能安装意愿吗？”之前，被迫先思考应该点开 `05-能源/` 还是 `07-经济/` 还是 `04-电力工程/`——这直接扼杀了 10 秒捕获的目标。
2. **检索时的“路径记忆负担（Path Recall Burden）”**：三个月后找这条笔记，用户记不清当初放进了哪个子目录，不得不在多层折叠树中反复展开寻找。
3. **UUID 文件名与文件树的视觉冲突**：**[已验证事实]** 为保证跨端重命名安全与离线零冲突，Knowledge OS 采用 `<UUID>.md` 作为物理文件名（如 `Inbox/4dbd362e-9c89-49ab-bc0c-e85baa7ae7d5.md`）。如果让用户直接浏览左侧文件夹树，看到的将是一排毫无可读性的 UUID 字符串！

### 3.2 “存储层”与“交互层”彻底解耦架构

**[设计方案]** 我们确立 **“物理目录仅供程序寻址，人类交互 100% 走工作台、检索与知识地图”** 的架构铁律：

```mermaid
flowchart TB
    subgraph Physical["底层物理文件层 (用户日常隐藏 / 零手动拖拽)"]
        F1["Inbox/<UUID>.md (新捕获原始灵感)"]
        F2["Notes/<UUID>.md (正式问题/概念/研究)"]
        F3["Sources/<UUID>.md (外部图书/论文/视频来源卡)"]
        F4["Reviews/<UUID>.json & Receipts/<UUID>.json (提议与审计回执)"]
        F5["System/taxonomy.json & Bases/*.base (受控词表与视图定义)"]
    end

    subgraph Logical["顶层人类交互入口层 (三大无文件夹交互通道)"]
        E1["通道 A：角色工作台 (Workbenches)<br/>桌面/移动首页 · 灵感宇宙 · 审核中心 · 研究院"]
        E2["通道 B：键盘极速检索 (Keyboard-First Search)<br/>Quick Switcher (标题/Aliases) · 属性过滤检索 · 本地 FTS5"]
        E3["通道 C：十二领域世界地图 (World Map)<br/>D01-D12 多归属视口 + 五维正交分面主题导航"]
    end

    Physical -.->|"由 UUID / YAML Properties / Bases 自动映射"| Logical
```

### 3.3 弱化文件夹的五项具体工程与交互措施

1. **物理目录扁平化封顶（固定 7 个系统级平铺桶，禁止用户新建子文件夹）**：
   **[已验证事实]** 对齐 `Knowledge-OS-Lab` 现有结构，全库固定为 `Inbox/`、`Notes/`、`Sources/`、`World/`、`Reviews/`、`Receipts/`、`Bases/`、`System/`、`Attachments/`。**用户在整个使用生命周期中，永远不需要右键“新建文件夹”，也永远不需要把文件从 A 文件夹拖到 B 文件夹**。笔记生命周期的流转完全由 `ai_status`（`pending` → `review` → `approved`）与 `type`（`idea` → `question` / `concept` / `research`）属性驱动。
2. **解决 `<UUID>.md` 在界面中的可读性问题（Display Title Resolution）**：
   **[设计方案]** 既然物理文件名是 `<UUID>.md`，如何让用户在 Bases 表格、卡片、双链和快速切换器中看到人类可读标题？
   - **双链显示名语法**：**[已验证事实]** `services/vault_core.py` 第 319 行在发布批准链接时，已自动生成带可读别名的双链格式：`[[<target_uuid>|<笔记首行可读标题>]]`（例如 `[[1eaacebd-c850-468d-8a5d-0a417b08e9f1|电力供应]]`）。在阅读与实时预览模式下，用户看到的完全是“电力供应”而非 UUID。
   - **Frontmatter `title` / `aliases` 与首行 `# H1` 协同**：在 `DATA_STANDARD_V0.1` 的基础上，确保每篇笔记正文第一行为 `# 可读标题`，且在批准发布时将 `suggested_title` 写入 `aliases` 列表首项。这样在 Obsidian 原生 **Quick Switcher（`Ctrl+O`）** 中开启 `Show existing only` 与别名搜索时，输入中文标题或拼音首字母即可直接命中 `<UUID>.md`！
   - **Bases 视图公式列（Formula Title Column）**：在 `.base` 视图中，通过 `aliases` 属性列或公式展示可读标题与首句摘要，将冰冷的 `file.name`（UUID）弱化为末尾的迷你跳转锚点。
3. **左侧边栏重构：用“书签工作台（Bookmarks）”取代“文件列表（Files）”**：
   **[设计方案]** 默认折叠或关闭左侧 `Files`（文件列表）标签页，将原生 **Bookmarks（书签）** 设为左侧栏唯一常驻主视图，固定以下 7 个顶层锚点：
   - `🏠 00 · 知识控制台 (Home)`
   - `🌌 01 · 灵感宇宙 (Idea Universe)`
   - `⚖️ 02 · 审核中心 (Review Center)`
   - `🗺️ 03 · 十二领域世界地图 (World Map)`
   - `🏛️ 04 · 私人数字图书馆 (Digital Library)`
   - `🔬 05 · 个人研究院与工作台 (Research & Projects)`
   - `🧠 06 · 第二大脑与学习中心 (Second Brain & Learning)`
4. **核心工作区一键切换（Obsidian Core Workspaces）**：
   利用 Obsidian 原生 **Workspaces（工作区）** 插件，预置 4 套窗口布局，通过快捷键或首页顶部导航栏一键切换：
   - **布局 1：`[捕获与分诊模式]`**（左：灵感宇宙卡片流；右：审核中心对比面板）
   - **布局 2：`[跨学科探索模式]`**（左：十二领域世界地图；中：领域/主题 Base 视图；右：概念笔记详情与反向链接）
   - **布局 3：`[深度精读与研究模式]`**（左：来源笔记 `type: source`；中：研究课题 `type: research` 或 `.canvas` 白板；右：本地混合检索证据栏）
   - **布局 4：`[主动回忆学习模式]`**（单栏无干扰专注窗口，隐藏所有侧边栏，仅展示 `understanding != can_apply` 的概念自测卡）

---

## 4. 桌面端首页与移动端首页完整设计

### 4.1 桌面端首页（Windows 知识控制台 `Home.md`）

#### 4.1.1 设计定位与信息层级
桌面首页不是“静态装饰画”，而是用户的**每日认知态势感知与高频行动跳板（Actionable Command Center）**。首屏必须在 **0 滚动（1080p/2K 屏幕首屏可见）** 内回答三个问题：
1. **现在有什么需要我处理的？**（待审灵感数、冲突/异常提醒、今日历史灵感再发现）
2. **我想去哪个领域或工作台？**（十二领域世界地图矩阵、七大核心模块直达）
3. **我最近在推进什么研究与学习？**（活跃研究问题 `type: research`、待自测概念 `understanding: not_assessed`）

#### 4.1.2 桌面端首页高保真布局线框图（16:9 宽屏响应式三区网格）

```text
+======================================================================================================+
| 🏠 Knowledge OS · 个人知识操作系统控制台                      [⚡ 记一条灵感] [⚖️ 审核队列] [🔍 全局检索] |
+======================================================================================================+
| 【第一区：高频行动与认知脉冲栏 (3 列并排 Callout 卡片 · 高度 180px)】                                  |
| +------------------------------+ +--------------------------------+ +------------------------------+ |
| | 🌌 灵感捕获与待办脉冲         | | ⚖️ AI 提案审核中心              | | 🕰️ 历史灵感再发现 (Serendipity)| |
| | • 待生成建议 (pending): 3 条  | | • 高置信待批 (review): 5 条     | | “为什么盈利的店没钱发工资？” | |
| | • 跨端冲突 (conflict): 0 条   | | • 待核验新主题草案: 1 个        | | 捕获于 14天前 · 尚未写个人理解 | |
| | -> [[Inbox/灵感宇宙|进入宇宙]]| | -> [[Reviews/审核中心|一键批审]]| | -> [打开深化]  [换一批]      | |
| +------------------------------+ +--------------------------------+ +------------------------------+ |
+------------------------------------------------------------------------------------------------------+
| 【第二区：十二领域世界地图视口矩阵 (4×3 紧凑网格 · 点击直达多归属领域视图)】                           |
| +----------------------+ +----------------------+ +----------------------+ +-----------------------+ |
| | D01 数学与基础科学    | | D02 信息与计算技术    | | D03 生命科学与医疗健康| | D04 工程制造与基础设施 | |
| | 统计·物理·地球·系统   | | 软件·AI·数据·HCI     | | 生物·医学·公卫·神经   | | 机械·电子·材料·交通    | |
| +----------------------+ +----------------------+ +----------------------+ +-----------------------+ |
| | D05 能源资源与生态    | | D06 农业与食品        | | D07 经济金融与商业    | | D08 政治法律与国际关系 | |
| | 电力·气候·双碳·循环   | | 农学·灌溉·食品·营养   | | 宏观·金融·会计·供应链 | | 政策·法学·国际·安全    | |
| +----------------------+ +----------------------+ +----------------------+ +-----------------------+ |
| | D09 社会人口与教育    | | D10 心理行为与认知    | | D11 历史哲学与宗教    | | D12 文化艺术与传播     | |
| | 社会·人口·教育·体育   | | 认知·决策·情绪·习惯   | | 历史·考古·哲学·逻辑   | | 语言·文学·艺术·游戏    | |
| +----------------------+ +----------------------+ +----------------------+ +-----------------------+ |
+------------------------------------------------------------------------------------------------------+
| 【第三区：四大专业工作台动态视图 (2×2 嵌入式原生 Bases 面板)】                                         |
| +-----------------------------------------------+ +------------------------------------------------+ |
| | 🔬 个人研究院 & 项目工作台 (Active Research)   | | 🧠 第二大脑 & 学习中心 (Learning & Recall)      | |
| | ![[Bases/活跃研究与问题.base]]                 | | ![[Bases/待复述与检验概念.base]]                | |
| | • [假设] 滴灌能否降低用水？ (D05,D06 · 未核实) | | • [概念] 现金流 (D07 · not_assessed -> 去自测)  | |
| | • [问题] 峰谷电价与储能意愿 (D05,D07 · 待查证) | | • [概念] 条件概率 (D01 · can_explain)          | |
| +-----------------------------------------------+ +------------------------------------------------+ |
| | 🏛️ 私人数字图书馆 (Recent Sources)             | | 🌌 灵感宇宙最近时间流 (Recent Captures)         | |
| | ![[Bases/数字图书馆.base#最近精读]]            | | ![[Bases/灵感宇宙.base#最近7天]]                | |
| | • [图书] 城市用水统计说明 (ast-995f · 已关联)  | | • 画作《冷链》的配色 (pending · 刚刚)           | |
| +-----------------------------------------------+ +------------------------------------------------+ |
+======================================================================================================+
```

#### 4.1.3 桌面首页可直接落地的 Markdown 源码（`Home.md`）

```markdown
---
id: "00000000-0000-4000-8000-000000000000"
schema_version: 1
created: "2026-11-27T12:00:00Z"
type: concept
domains: []
topics: []
source_kind: personal
verification: unverified
understanding: not_assessed
ai_status: approved
privacy: private
cssclasses:
  - kos-home
  - kos-wide
---
# Knowledge OS · 知识操作系统控制台

> [!kos-grid-3] 核心脉冲与高频入口
> > [!tip] 🌌 灵感宇宙 (Idea Universe)
> > **10 秒零分类捕获 · 原文 100% 保护**
> > - [[Inbox/灵感宇宙|⚡ 打开灵感宇宙时间流与卡片墙]]
> > - [[System/Templates/灵感模板|📝 查看标准捕获模板]]
>
> > [!warning] ⚖️ 审核中心 (Review Center)
> > **AI 仅提议 · 人工一键批审 · 不可变回执**
> > - [[Reviews/审核中心|🔍 进入待审核提案队列]]
> > - 严格区分：`本人原话` / `AI 提议` / `未核实`
>
> > [!example] 🏛️ 图书馆与研究院
> > **知识与大文件分离 · 问题驱动研究**
> > - [[Sources/数字图书馆|📚 私人数字图书馆 (Sources)]]
> > - [[World/世界地图|🗺️ 十二领域世界地图总览]]

## 🗺️ 十二领域世界地图（多归属探索视口）

> [!kos-domain-grid]
> - **[[World/D01-数学与基础科学|D01 · 数学与基础科学]]**
>   数学 · 统计 · 物理 · 化学 · 天文 · 地球与系统理论
> - **[[World/D02-信息与计算技术|D02 · 信息与计算技术]]**
>   计算机 · 软件 · AI · 数据 · 网络安全 · 人机交互
> - **[[World/D03-生命科学与医疗健康|D03 · 生命科学与医疗健康]]**
>   生物 · 医学 · 公共卫生 · 药学 · 神经生理 · 运动健康
> - **[[World/D04-工程、制造与基础设施|D04 · 工程、制造与基础设施]]**
>   机械 · 电子 · 材料 · 建筑 · 交通 · 航空航天
> - **[[World/D05-能源、资源与生态环境|D05 · 能源、资源与生态环境]]**
>   能源 · 电力 · 资源 · 生态 · 气候 · 循环利用
> - **[[World/D06-农业与食品|D06 · 农业与食品]]**
>   农学 · 园艺 · 土壤灌溉 · 林牧渔 · 食品与营养
> - **[[World/D07-经济、金融与商业|D07 · 经济、金融与商业]]**
>   经济 · 金融 · 会计 · 企业 · 营销 · 管理与供应链
> - **[[World/D08-政治、法律与国际关系|D08 · 政治、法律与国际关系]]**
>   政治 · 公共政策 · 法律 · 国际关系 · 安全
> - **[[World/D09-社会、人口与教育|D09 · 社会、人口与教育]]**
>   社会 · 人口 · 社区 · 教育 · 学习方法 · 体育生活
> - **[[World/D10-心理、行为与认知|D10 · 心理、行为与认知]]**
>   心理 · 认知 · 决策 · 情绪 · 动机与习惯
> - **[[World/D11-历史、哲学与宗教|D11 · 历史、哲学与宗教]]**
>   历史 · 考古 · 哲学 · 逻辑 · 伦理与宗教
> - **[[World/D12-文化、艺术与传播|D12 · 文化、艺术与传播]]**
>   语言 · 文学 · 视觉艺术 · 音乐 · 影视 · 游戏与设计

---

## ⚖️ 待处理与待审核灵感脉冲

![[Bases/审核队列.base]]

## 🔬 个人研究院与学习中心（问题 · 假设 · 概念掌握度）

![[Bases/世界地图.base]]
```

---

### 4.2 移动端首页（鸿蒙 OS 手机端极速捕获与轻量查阅台）

#### 4.2.1 移动端人机工学与鸿蒙（HarmonyOS）兼容性严谨声明

> [!IMPORTANT]
> **鸿蒙 OS 兼容性事实与未实测声明（Constraint Enforcement）**：
> 1. **[已验证事实]** Obsidian 官方仅提供 Android APK 与 iOS 客户端，未提供 HarmonyOS 原生应用（`.hap` / `.app`）。
> 2. **[未实测声明]** 截至本报告发布时，**用户的具体鸿蒙机型、HarmonyOS 系统版本（HarmonyOS 4.x AOSP 兼容环境 vs HarmonyOS NEXT / 5.0+ 纯血鸿蒙卓易通/铠大师容器环境）、文件目录挂载权限及同步服务均未进行真机实测，因此严禁宣称鸿蒙移动端兼容性已通过**。
> 3. **[设计方案：三级渐进降级架构（3-Tier Graceful Degradation）]**：
>    - **Tier 1（当鸿蒙真机实测可流畅运行 Obsidian Android APK 且本地目录可读写时）**：使用下方设计的**移动端专属单列首页（`Mobile-Home.md`）** + 底部工具栏一键新建 `<UUID>.md`。
>    - **Tier 2（当 Obsidian APK 在鸿蒙容器内启动偏慢 `> 5s`，无法达到 10 秒冷启动捕获目标时）**：采用**鸿蒙系统级锁屏/桌面负一屏备忘录或本地纯文本快捷方式**作为“0 秒前端捕获器”，保存为单条 UTF-8 `.txt/.md`，后续通过局域网/文件共享导入桌面 `tools/lab.py capture` 管道。
>    - **Tier 3（当跨端自动双向同步未获批或不可用时）**：手机端严格作为**离线捕获与只读快照端**，界面显式标注 `已存本机 · 等待桌面同步`，绝不假装已上云。

#### 4.2.2 移动端首页设计原则（单手大拇指热区 · Thumb-Zone Ergonomics）
手机屏幕窄（通常 360px–430px 逻辑宽度），桌面端的“三栏并排”在手机上会挤压成无法阅读的竖条。因此：
- **响应式自动折叠**：通过 CSS `@media (max-width: 768px)`，桌面端的多列网格在手机端自动流式坍缩为单列全宽卡片，触控点击热区高度强制 `≥ 48px`。
- **首屏聚焦 80% 场景**：手机端不做复杂的 AI 提案多维对比审批（桌面是唯一发布端），手机首屏前 50% 面积固定为**“10 秒极速捕获按钮 + 最近捕获确认列表”**，让用户写完立刻看到“已存本机”的安心反馈；下半屏为**“历史已批知识检索与十二领域折叠抽屉”**。

#### 4.2.3 移动端首页交互线框图（竖屏单列 · 拇指友好布局）

```text
+---------------------------------------------+
| 🌌 Knowledge OS Mobile          [离线可用]  |
+---------------------------------------------+
|                                             |
|  +---------------------------------------+  |
|  |         ⚡ 记一条灵感 / 问题           |  |  <-- 高度 64px 巨型主按钮
|  |     (无需写标题 · 无需选分类 · 10秒)   |  |      (绑定新建 UUID 灵感模板)
|  +---------------------------------------+  |
|                                             |
|  ▼ 刚刚记下 (本机已保存 · 待桌面批处理)      |
|  +---------------------------------------+  |
|  | 📝 峰谷电价会改变储能安装意愿吗？      |  |
|  |    今天 19:42 · [pending] · 仅本机     |  |
|  +---------------------------------------+  |
|  | 📝 卖出商品后，为什么还没有收到钱？    |  |
|  |    今天 12:03 · [approved] · D07       |  |
|  +---------------------------------------+  |
|                                             |
|  ▼ 🔍 快速找回与世界地图                    |
|  +------------------+ +------------------+  |
|  | 🗺️ 十二领域地图   | | 📚 数字图书馆卡片 |  |  <-- 2×2 大触控方块 (高 56px)
|  +------------------+ +------------------+  |
|  | 🔬 我的研究问题   | | 🎲 随机回顾一条   |  |
|  +------------------+ +------------------+  |
|                                             |
|  ► 展开十二领域入口 (D01 - D12)             |  <-- 默认折叠，点击展开单列清单
+---------------------------------------------+
| [⬅️]    [🔍 搜索]    [➕ 新建]    [🔖 书签]  |  <-- Obsidian 移动端底部拇指栏
+---------------------------------------------+
```

---

## 5. 重点设计一：灵感宇宙（Idea Universe）全链路交互架构

**灵感宇宙**是 Knowledge OS 的心脏。它必须同时满足两个看似矛盾的目标：**输入端极度宽松自由（10 秒零思考捕获任何碎片想法、疑问、观点、假设）**，而**输出端极度严谨有序（零幻觉链接、100% 原文字节不变、受控多领域归属、事实与观点严格分离）**。

我们为灵感宇宙设计了 **七大核心子系统** 的闭环体验：

```mermaid
sequenceDiagram
    autonumber
    actor User as 用户 (手机/桌面)
    participant Capture as 1. 极速捕获器<br/>(Inbox/<UUID>.md)
    participant Stream as 2/3. 时间流与卡片墙<br/>(灵感宇宙.base)
    participant Engine as 4/5. 自动分类与关联引擎<br/>(Local Rule / LLM Gatekeeper)
    participant Review as 6. 审核中心<br/>(Reviews/<UUID>.json)
    participant Rediscover as 7. 历史灵感再发现<br/>(Serendipity & Deepening)

    User->>Capture: 输入一句话原话 (0标题/0标签/0文件夹)
    Capture-->>Stream: 落盘 UTF-8 原文 + 计算 input_hash (ai_status: pending)
    Stream->>Engine: 桌面批处理触发 propose (快照原文与候选版本)
    Engine->>Engine: 受控词表匹配 + 负向排除词拦截 + Top-5 真实候选召回
    Engine-->>Review: 生成严格 JSON 提案封套 (domains/topics/links/reasons)
    User->>Review: 审阅对比 (一键采纳高置信 / 勾选部分链接 / 拒绝伪关联)
    Review-->>Stream: 先写不可变回执 Receipts/<UUID>.json → 原子更新 YAML (ai_status: approved)
    Rediscover->>User: 按“高关联未深化 / 久未回答问题”推送每日 3 条回顾
    User->>Rediscover: 点击“写我的理解”或“立项为研究课题” (生成新笔记并回指原灵感)
```

### 5.1 子系统 1：10 秒快速捕获（Zero-Friction Capture）

#### 5.1.1 交互黄金法则：输入与整理解耦
- **零前置表单**：捕获界面**严禁弹出**“请选择领域 D01-D12”、“请选择笔记类型”、“请输入标题”等弹窗。
- **单文件单灵感（One File Per Capture）**：每次捕获独立生成 `Inbox/<UUID>.md`。**[已验证事实]** 这样彻底消除了手机和电脑同时向同一个 `Inbox.md` 文件末尾追加文本导致的 Git/Sync 合并冲突。
- **三种极速入口**：
  1. **桌面全局热键 / CLI 极速框**：在 Windows 桌面按下快捷键或运行 `python tools/lab.py capture --text "原话"`，1 秒内落盘返回 `note_id`。
  2. **Obsidian 内部一键新建**：点击左上角/首页 `[⚡ 记一条灵感]`，应用 `System/Templates/灵感模板.md`，光标直接定位在 `---` 下方第一行，写完即走（Obsidian 自动保存）。
  3. **移动端下拉/底栏一键新建**：在手机端将底部浮动动作按钮（FAB）或下拉 Quick Action 绑定为“在 `Inbox/` 新建带模板笔记”，从解锁手机桌面到输入完成控制在 **≤ 10 秒**（待鸿蒙真机实测计时）。

### 5.2 子系统 2 & 3：时间流（Timeline Stream）与卡片浏览（Card Gallery）

**[设计方案]** 利用 Obsidian 原生 **Bases（`.base`）** 的多视图切换能力，我们在 `Bases/灵感宇宙.base` 中同时定义 **4 个正交视图选项卡**，用户无需编写任何查询语句即可在顶部标签栏一键切换：

| 视图选项卡名称 | 原生 Base `type` | 排序与分组逻辑 | 交互用途与视觉呈现 |
|---|---|---|---|
| **① 🕒 灵感时间流** | `type: cards` *(或 tall table)* | 按 `created` 降序（最新在上），不分组 | 像刷社交媒体时间线（Twitter/Flomo 流）一样纵向浏览所有灵感原话、创建时间与当前处理状态徽章。 |
| **② 🗂️ 灵感卡片墙** | `type: cards` | 按 `type`（问题/灵感/观点）分组，组内按 `created` 降序 | 像 Capacities / Heptabase 一样以响应式网格卡片（3~4 列）浏览，突出展示 `statement_kind`（问题 `❓` / 观点 `💭` / 假设 `🧪`）与领域色标。 |
| **③ ⏳ 待处理收件箱** | `type: table` | 过滤 `ai_status == "pending" \|\| ai_status == "review"` | 聚焦尚未完成分类与关联审批的原始记录，直观看到哪些刚从手机同步过来。 |
| **④ 💎 待深化问题池** | `type: cards` | 过滤 `type == "question" && understanding == "not_assessed"` | 专门聚合所有“提了好问题、已分类，但本人还没写出解释或找齐证据”的高价值种子。 |

#### 可直接使用的 `Bases/灵感宇宙.base` 升级版配置：

```json
{
  "filters": {
    "or": [
      "file.folder == \"Inbox\"",
      "type == \"idea\"",
      "type == \"question\""
    ]
  },
  "properties": {
    "type": { "displayName": "类型" },
    "statement_kind": { "displayName": "语句性质" },
    "domains": { "displayName": "所属领域" },
    "topics": { "displayName": "受控主题" },
    "ai_status": { "displayName": "处理状态" },
    "verification": { "displayName": "核实状态" },
    "understanding": { "displayName": "掌握度" },
    "created": { "displayName": "捕获时间" },
    "related": { "displayName": "已批关联" }
  },
  "views": [
    {
      "type": "cards",
      "name": "🕒 灵感时间流 (卡片)",
      "order": [
        "created",
        "file.name",
        "type",
        "statement_kind",
        "domains",
        "ai_status"
      ]
    },
    {
      "type": "cards",
      "name": "🗂️ 按类型卡片墙",
      "groupBy": {
        "property": "type",
        "direction": "ASC"
      },
      "order": [
        "file.name",
        "statement_kind",
        "domains",
        "topics",
        "related",
        "verification"
      ]
    },
    {
      "type": "table",
      "name": "📋 全景清单表",
      "order": [
        "file.name",
        "type",
        "statement_kind",
        "domains",
        "topics",
        "ai_status",
        "verification",
        "created"
      ]
    }
  ]
}
```

### 5.3 子系统 4 & 5：受控自动分类与防幻觉相关知识推荐

**[已验证事实]** 在传统 AI 笔记插件中，AI 往往每次随意捏造新标签（如今天打 `#AI`、明天打 `#人工智能`、后天打 `#大模型技术`），或者捏造根本不存在的 `[[幽灵笔记]]`。Knowledge OS 在交互与底层引擎（参见 `services/vault_core.py`）上实施了三重硬约束：

1. **分类只在受控词表内自动落位，新词强制进缓冲池**：
   - `domain_ids`：只能从 `D01`–`D12` 中选择 0~3 个（允许空集弃权，绝不强行凑数）。
   - `approved_topic_ids`：只能从 `System/taxonomy.json` 已批准的受控主题 ID（如 `T-0001` 人工智能、`T-0006` 现金流）中匹配 0~5 个。
   - **语义触发词（Triggers）与负向排除词（Negative Cues）透明化**：例如当用户写下“盈利的店却没钱发工资”时，即便原文没有出现“现金流”三个字，引擎通过 `T-0006` 的 `triggers: ["盈利却没钱", "没钱发工资"]` 自动命中 `T-0006 (现金流)` 与 `D07 (经济、金融与商业)`；反之，当用户写下“展览上的《冷链》是画作标题，我想记录灰蓝配色”时，引擎通过 `T-0008 (冷链物流)` 的 `negative: ["画作", "配色", "油画", "展览作品"]` **自动拦截误关联**！
2. **相关知识推荐的“三要素透明展示（Target + Relation + Reason）”**：
   - 任何推荐链接必须同时向用户展示：
     1. **真实候选目标（`target_id` + 可读标题 + 悬停预览全文）**：100% 必须在本次本地候选快照白名单内；
     2. **四类有向语义关系（`relation`）**：
        - `related`（相关联系）
        - `example_of`（当前灵感是目标概念的具体实例/案例）
        - `extends`（当前灵感推进、深化或补充了目标笔记）
        - `contrasts_with`（当前灵感与目标笔记存在明确反例、分歧或张力）
     3. **可核查的推荐理由（`reason`，1–160 字纯文本）**：明确告诉用户“为什么推荐这条笔记”（如：`命中受控主题「现金流」同义触发词「没钱发工资」，目标笔记讨论了权责发生制下利润与现金流的时间差`）。
3. **事实、观点与假设的视觉隔离墙**：
   - 系统自动建议 `statement_kind`（`question` 问题 / `opinion` 个人观点 / `hypothesis` 待证假设 / `factual_claim` 事实陈述），但 **`verification` 字段强制锁定为 `unverified`（未核实）**。AI 绝无权限把任何一句话标记为 `supported`（已核实事实）。

### 5.4 子系统 6：审核中心（Review Center）交互架构

**[设计方案]** 审核中心的目标是让用户以**“审阅代码 Diff 一样清晰、像刷卡片一样轻快”**的体验完成把关。

#### 桌面端审核中心三栏同屏对比视图（Side-by-Side Diff & Triage Layout）

```text
+======================================================================================================+
| ⚖️ 审核中心 (Review Center)                  待审: 4 条 (高置信: 3 · 需人工消歧: 1)   [⚡ 一键批准高置信] |
+----------------------+---------------------------------------+---------------------------------------+
| 【左栏：待审队列】    | 【中栏：原始记录 (100% 字节只读保护)】 | 【右栏：AI 提案与逐项取舍面板】        |
|                      |                                       |                                       |
| ▶ 1. 盈利却没钱发工资 | ID: 206bf560-5ed4-...                 | 📌 建议标题: 盈利门店的现金流短缺问题   |
|   [🟢 高置信 · D07]  | 时间: 2026-11-27 12:08 · 私密: private| 🏷️ 建议类型: [question ▼] (语句: 问题) |
|                      | 哈希: sha256:8f9c2a... (未篡改 ✓)     |                                       |
|   2. 峰谷电价与储能   | ------------------------------------- | 🌍 建议领域 (最多3个):                 |
|   [🟢 高置信 · D05/07]| 为什么盈利的店仍可能没有现金发工资？  |    [✓] D07 · 经济、金融与商业          |
|                      |                                       |    [ ] + 添加其他领域...              |
|   3. 画作《冷链》配色 |                                       |                                       |
|   [🟡 已拦截负向词]   |                                       | 🎯 建议受控主题:                       |
|                      |                                       |    [✓] T-0006 · 现金流 (触发:没钱发工资)|
|   4. 滴灌能否降用水   | ------------------------------------- |                                       |
|   [🔴 源已改动·冲突]  | 🛡️ 认识论护栏:                         | 🔗 候选知识关联 (悬停可预览目标全文):   |
|                      | • 来源性质: personal (本人提问)        |    [✓] [[n06|权责发生制与现金流]]      |
|                      | • 核实状态: unverified (保持未核实)    |        关系: [related ▼]              |
|                      | • 掌握程度: not_assessed              |        理由: 解释账面利润与账期回款差异|
|                      |                                       |                                       |
|                      |                                       | [✅ 批准勾选项 (Enter)] [🚫 仅批分类，拒链接]|
|                      |                                       | [⏳ 稍后处理 (S)]       [🔄 重新生成提案] |
+----------------------+---------------------------------------+---------------------------------------+
```

#### 审核中心异常与防御状态交互（Edge Cases UX）
1. **原文在提案生成后被修改（Stale Proposal）**：右栏顶部高亮琥珀色横幅 `⚠️ 原文或候选笔记已发生变更（SHA-256 不匹配），旧提案已锁定禁止直接发布`，提供 `[🔄 基于最新原文重新生成建议]` 按钮。
2. **仅接受分类、拒绝错误链接（Partial Approval）**：例如 AI 分类 `D12` 正确，但推荐了一条牵强的链接。用户只需取消勾选该链接（或执行 `review <UUID> --reject-links "语境为艺术画作，非冷链运输" --yes`），系统将领域写入笔记，同时将拒绝理由记入 `Receipts/<receipt_id>.json`，供日后优化负向词表。
3. **随时可撤销（One-Click Undo via Receipt）**：每篇已批准笔记的 `review_ref` 指向对应的回执 UUID。由于回执完整记录了 `previous_state`（审批前的所有 YAML 字段值），用户随时可一键回滚至审批前状态，且若期间用户又手动修改过笔记，系统会先弹出差异对比而非粗暴覆盖。

### 5.5 子系统 7：历史灵感再发现（Serendipity & Deepening Engine）

**[研究推论]** 绝大多数笔记软件沦为“数字坟场（Digital Graveyard）”的原因，是捕获的灵感一旦沉入时间线底部，就再也不会被看见。但传统的“完全随机漫步（Random Note）”效率极低——随机抽出一张毫无上下文的旧卡片往往只能让人关掉它。

**[设计方案]** 我们设计**“有上下文锚点的四大智能再发现机制（Contextual Serendipity）”**：

| 再发现触发场景 | 算法与筛选逻辑（基于本地 YAML + 回执 + 索引） | 用户界面呈现位置与交互动作 |
|---|---|---|
| **1. 同主题聚类唤醒（Cluster Critical Mass）** | 当某个受控主题（如 `T-0003 能源经济学`）下累积的 `idea` / `question` 达到 **≥ 5 条**，但该主题下尚无任何本人撰写的 `type: concept` 或 `type: research` 笔记时触发。 | 在首页与该领域页顶部弹出提示：<br>`💡 你在「能源经济学」下已积累 5 条零散问题/灵感，是否开启一张 Canvas 白板或合成一篇概念笔记？` |
| **2. 新旧碰撞唤醒（New-Meets-Old Echo）** | 当今天新捕获一条灵感并生成候选链接时，若命中的候选笔记是一条 **> 30 天前捕获、且 `understanding == "not_assessed"` 的历史灵感/问题**。 | 在审核中心右栏高亮显示 **`🕰️ 唤醒 45 天前的旧疑问`** 徽章，提示用户：“你两个月前也问过类似问题，要把它们合并升级为个人研究院课题吗？” |
| **3. 观点与反证张力唤醒（Cognitive Tension）** | 筛选存在 `contrasts_with`（反例/分歧关系）或 `verification == "disputed"`（存在争议）的笔记对。 | 在个人研究院面板展示 **`⚡ 待裁决认知冲突`**，引导用户寻找第三方 `type: source` 文献证据来消解矛盾。 |
| **4. 每日 3 条微回顾（Daily 3 Triage）** | 优先抽取：`type == "question"` 且 `created < 7天前` 且 `related != []`（已有线索但本人尚未写下 `## 我的理解`）的记录，每日固定上限 3 条。 | 位于桌面首页右上角卡片。提供三个明确出口：<br>① **[✍️ 写我的解释]**（升级为 `type: concept`，将 `understanding` 设为 `can_explain`）；<br>② **[🔬 立项为研究]**（新建 `type: research`，复制原链接为研究起点）；<br>③ **[⏳ 暂存归档]**（保持现状，30 天内不再推送）。 |

---

## 6. 重点设计二：十二领域世界地图及跨学科探索体验

### 6.1 设计核心：从“排他性文件夹”到“多归属透视镜（Poly-hierarchical Viewports）”

**[已验证事实]** 依据 `R01_WORLD_KNOWLEDGE_TAXONOMY.md` 与 `System/taxonomy.json`，Knowledge OS 的世界地图由固定的 **十二大领域（`D01`–`D12`）** 作为 L1 顶层视口，配合 **L2 五维正交知识分面（学科 `discipline` / 技术 `technology` / 产业 `industry` / 概念与方法 `concept` / 现实议题 `issue`）** 与 **L3 原子知识笔记（`<UUID>.md`）** 构成。

**核心交互体验法则**：
1. **单一权威实体，多视口同时可见（Single Source of Truth, Multi-Viewport Visibility）**：
   一篇关于《峰谷电价会改变储能安装意愿吗？》的笔记，物理上只有 **1 份文件**（`Notes/<UUID>.md`），其属性为 `domains: ["D05", "D07"]`, `topics: ["T-0003", "T-0004"]`。当用户从 **D05（能源、资源与生态环境）** 进入时能看到它；从 **D07（经济、金融与商业）** 进入时也能看到它；点击任意一处，打开的都是同一个 UUID 笔记。
2. **拒绝空目录：按需生长的受控主题（Zero Empty Nodes）**：
   世界地图绝不预先生成几千个空白的三级学科 Markdown 文件。每个领域页（`World/D01..D12.md`）由**“领域边界说明（Scope Note）+ 五维分面导航矩阵 + 动态 `.base` 视图”**组成，只有当某个主题下真正存在已批准笔记时，才在视图中呈现。

### 6.2 世界地图总览页（`World/世界地图.md`）视觉与空间拓扑布局

我们将十二大领域按照人类认知的三大宏域（**自然与基础科学群 `D01-D03`**、**工程物质与生态产业群 `D04-D06`**、**社会制度与经济行为群 `D07-D10`**、**人文历史与艺术传播群 `D11-D12`**）进行色彩编码与空间分区：

```text
+======================================================================================================+
| 🗺️ 世界知识地图 (World Knowledge Map)          “十二领域为多归属视口 · 单一实体只维护一份权威笔记”      |
+======================================================================================================+
| 【宏域 I：数理基础、信息与生命 (Natural, Computational & Life Sciences)】                              |
| +--------------------------------+ +--------------------------------+ +----------------------------+ |
| | 🔵 D01 · 数学与基础科学         | | 💠 D02 · 信息与计算技术         | | 🟢 D03 · 生命科学与医疗健康 | |
| | 数学·统计·物理·化学·天文·地球   | | 计算机·软件·AI·数据·安全·HCI   | | 生物·医学·公卫·药学·神经   | |
| | 核心主题: 条件概率 / 系统论     | | 核心主题: 人工智能 / 向量检索   | | 核心主题: 生理节律 / 循证医学| |
| +--------------------------------+ +--------------------------------+ +----------------------------+ |
|                                                                                                      |
| 【宏域 II：工程技术、能源生态与农食系统 (Engineering, Earth & Sustenance Systems)】                    |
| +--------------------------------+ +--------------------------------+ +----------------------------+ |
| | ⚙️ D04 · 工程、制造与基础设施   | | 🌿 D05 · 能源、资源与生态环境   | | 🌾 D06 · 农业与食品         | |
| | 机械·电子·材料·建筑·交通·航天   | | 能源·电力·气候·生态·污染与循环  | | 农学·灌溉·林牧渔·食品·营养 | |
| | 核心主题: 电力供应 / 冷链物流   | | 核心主题: 能源经济学 / 电力供应 | | 核心主题: 食物浪费 / 冷链物流| |
| +--------------------------------+ +--------------------------------+ +----------------------------+ |
|                                                                                                      |
| 【宏域 III：经济商业、政法治理、社会教育与心理认知 (Social, Economic & Cognitive Systems)】            |
| +-----------------------+ +-----------------------+ +-----------------------+ +--------------------+ |
| | 🟠 D07 · 经济金融与商业| | ⚖️ D08 · 政治法律与国际| | 🏛️ D09 · 社会人口与教育| | 🧠 D10 · 心理行为认知| |
| | 宏观·金融·会计·供应链  | | 政策·法学·国际关系·安全| | 社会·人口·教育·学习方法| | 认知·决策·情绪·习惯 | |
| | 核心主题: 现金流/能源经济| | 核心主题: 监管合规     | | 核心主题: 主动回忆     | | 核心主题: 认知负荷  | |
| +-----------------------+ +-----------------------+ +-----------------------+ +--------------------+ |
|                                                                                                      |
| 【宏域 IV：历史哲思与文化艺术创造 (Humanities, Philosophy, Arts & Media)】                             |
| +-------------------------------------------------+ +----------------------------------------------+ |
| | 🟣 D11 · 历史、哲学与宗教                        | | 🎨 D12 · 文化、艺术与传播                     | |
| | 历史·考古·哲学·逻辑·认识论·伦理与宗教            | | 语言·文学·视觉艺术·音乐·影视·游戏设计·传播    | |
| | 核心主题: 科学哲学 / 知识论                      | | 核心主题: 游戏设计 / 视觉色彩                 | |
| +-------------------------------------------------+ +----------------------------------------------+ |
+------------------------------------------------------------------------------------------------------+
| 【跨学科全局检索与五维正交分面切换台】                                                                |
|  视图切换: [🌐 按领域分组 (D01-D12)]  [🏷️ 按受控主题分组 (Topics)]  [🔀 跨领域交叉笔记 (Domains >= 2)] |
|  ![[Bases/世界地图.base]]                                                                             |
+======================================================================================================+
```

### 6.3 单个领域入口页（以 `World/D05-能源、资源与生态环境.md` 为例）标准布局

每个领域页不是死板的表格，而是一个**“领域情报工作台”**，包含四个标准层次：
1. **L1 领域范围与正交消歧指南（Scope & Disambiguation Banner）**：用 2 句话说明本领域包含什么、以及容易混淆的边界如何切分（例如：`D05` 关注能源转型、电力调度与生态气候影响；若纯属电网变压器硬件制造归 `D04`，若涉及电价金融衍生品交易同时关联 `D05 + D07`）。
2. **L2 五维正交分面主题胶囊栏（5-Facet Topic Pills）**：展示挂靠在本领域下的受控主题（`System/taxonomy.json`）：
   - `📐 学科 (Discipline)`：`T-0003 能源经济学 (D05∩D07)`
   - `🏭 产业 (Industry)`：`T-0004 电力供应 (D04∩D05)`
   - `🌍 现实议题 (Issue)`：`T-0005 食物浪费 (D06∩D05)`
3. **L3 本领域动态知识库（内嵌 `Bases/D05.base` 多视图）**：
   - 视图 1：**按知识类型看**（`concept` 核心概念 / `question` 待解疑问 / `research` 研究课题 / `source` 外部文献资料）；
   - 视图 2：**按认知与核实状态看**（区分 `supported` 已核实基石知识 vs `unverified` 待查证假设）。
4. **L4 跨学科交汇点（Interdisciplinary Bridges）**：自动筛选同时包含 `D05` 及其他领域的跨界笔记（如 `D05 ∩ D07` 能源经济、`D05 ∩ D06` 农业滴灌节水）。

### 6.4 跨学科探索的三大核心交互模式（Interdisciplinary Exploration UX）

```mermaid
flowchart LR
    subgraph Mode1["模式一：双域交集透视 (Domain Intersection)"]
        D05["D05 能源与生态"] & D07["D07 经济与商业"] --> Inter["交集视图: D05 ∩ D07<br/>(峰谷电价 / 储能回报 / 碳定价)"]
    end

    subgraph Mode2["模式二：五维分面桥梁跳板 (Facet Pivot)"]
        NoteA["问题: 食堂剩菜为何难减？<br/>(D06 农业食品)"] --> Topic["共有议题分面:<br/>T-0005 食物浪费"] --> NoteB["笔记: 餐厨垃圾沼气发电<br/>(D05 能源生态)"]
    end

    subgraph Mode3["模式三：有向关系链路漫游 (Typed Relation Traversal)"]
        Q["question: 盈利却没钱？"] -- "related" --> C["concept: 现金流"] -- "contrasts_with" --> C2["concept: 权责发生制利润"]
    end
```

1. **交互模式一：跨学科交集过滤器（Interdisciplinary Lens）**
   在 `Bases/世界地图.base` 中新增一个专门的 **`🔀 跨学科交汇视图`**，通过过滤条件筛选出 `domains` 列表中包含 2 个或 3 个领域的跨界知识，或者在具体领域页查看“本领域与其他领域的联结”。用户能一眼发现自己知识库中最具创造力的交叉地带（例如 `D02 信息计算 ∩ D12 文化艺术` 下的 `T-0002 游戏设计`）。
2. **交互模式二：五维正交分面跳板（5-Facet Pivot Navigation）**
   当用户在阅读一篇属于 `D06 农业与食品` 的笔记时，点击其 YAML 属性栏中的主题标签 `T-0008 冷链物流`，即可拉出所有关联 `T-0008` 的笔记——此时用户会自然跨越到 `D04 工程、制造与基础设施` 下的冷藏温控技术笔记，实现**“以主题为桥，跨越学科边界”**。
3. **交互模式三：Canvas 跨学科综合研究台（Spatial Interdisciplinary Synthesis）**
   当用户针对一个复杂现实问题（如“新型储能商业化瓶颈”）开展跨学科研究时，新建一张 `.canvas` 白板，将 `D04` 的电池材料工程卡、`D05` 的电网调峰需求卡、`D07` 的峰谷价差套利模型卡与 `D08` 的电力市场监管政策卡同时拖入画布，用带标签的有向连线（`支持`、`制约`、`反例`）构建跨学科系统图景，最终沉淀为一篇 `type: research` 权威笔记。

---

## 7. 重点设计三：如何大幅降低 AI 分类审核负担？（Low-Friction Human-in-the-Loop Governance）

### 7.1 核心痛点诊断：为什么“每条都详细人工审核”会导致系统崩溃？

**[研究推论]** 依据 `ARCHITECTURE_V0.1.md`，“AI 只生成建议，必须经人工批准后写入不可变回执”是保证知识库零幻觉、原文 100% 安全的基石。然而，如果**每记录一条灵感，用户都必须打开命令行或复杂界面，逐字阅读 8 个 JSON 字段、手动输入 UUID 参数确认**，那么当每天捕获 15 条灵感时，审核就会变成沉重的行政负担（Review Fatigue），最终导致用户要么放弃捕获，要么无脑点“全部同意”（使人工审核沦为橡皮图章）。

### 7.2 降低 80% 审核负担的“五维减负架构（5-Pillar Friction Reduction）”

我们在**绝不违反“单桌面写入者、先回执后发布、100% 原文哈希重验、候选 ID 白名单”四大安全红线**的前提下，设计以下五层减负机制：

```mermaid
flowchart TD
    Raw["新捕获灵感流 (Inbox/<UUID>.md)"] --> Batch["第一层：异步微批处理 (Asynchronous Micro-Batching)<br/>捕获时 0 审核 · 桌面空闲时一键/定时批量生成 Proposals"]
    Batch --> Tier["第二层：三色置信度分层分流 (3-Tier Confidence Triage)"]

    Tier --> T1["🟢 Tier 1: 高置信确定性提案 (约占 65%)<br/>• 精确命中受控词表 label/aliases/triggers<br/>• 0 负向排除词 · 0 新词提议 · 候选唯一明确"]
    Tier --> T2["🟡 Tier 2: 多义/新主题/跨界提案 (约占 25%)<br/>• 含候选链接需选 · 或含新主题草案 · 或跨 2-3 域"]
    Tier --> T3["🔴 Tier 3: 空命中/冲突/异常提案 (约占 10%)<br/>• 0 匹配候选 (安全弃权) · 或原文已改 · 或同名消歧"]

    T1 --> Act1["极速动作：分组一键批量批准 (Batch Approve)<br/>扫视摘要表 -> 1 次点击生成 N 份独立 Receipts"]
    T2 --> Act2["轻量动作：卡片勾选分诊 (Checkbox Triage)<br/>默认全选高分项 -> 仅点击取消不想要的 1 项 -> Enter"]
    T3 --> Act3["零负担弃权：允许保留「纯原文无链接」直接归档<br/>绝不强迫用户为随手感想硬凑分类或关联"]
```

#### 机制一：捕获与审核时空解耦 + 一键全库批处理生成（`propose-all`）
- **交互规则**：用户白天在手机或电脑上记下 10 条灵感时，**0 次审核打断**。
- **批量提案预热**：回到桌面后，无需针对每个 UUID 单独运行一次 `propose <UUID>`，而是提供一键批量提案生成命令（或脚本快捷方式），一次性为所有 `ai_status == "pending"` 的记录生成 `Reviews/<UUID>.json` 提案并按确定性规则分流。

#### 机制二：三色置信度分层分诊（3-Tier Confidence Triage）
系统根据本地规则与候选匹配质量，自动将待审提案分为三档展示在审核中心：

| 分层等级 | 判定标准（100% 确定性可解释规则） | 视觉标识 | 用户操作成本与交互方式 |
|---|---|---|---|
| **🟢 Tier 1：免纠结快审区**<br>*(Fast-Track Ready)* | 1. 精确命中 `taxonomy.json` 中的 `label`、`aliases` 或 `triggers`；<br>2. 未触发任何 `negative` 负向词；<br>3. 无 `topic_suggestions` 新词草案；<br>4. 候选链接 `<= 2` 条且无重名歧义。 | 绿色徽章<br>`[🟢 确定性命中]` | **扫视 + 一键批量通过（平均 < 2 秒/条）**：<br>在紧凑表格中展示“原话首句 → 领域 `D07` / 主题 `现金流` → 关联 `[[权责发生制]]`”，用户视线扫过确认无误，直接点击 **[✅ 批量批准本组高置信提案]**（底层逐条校验 SHA-256 并逐条生成独立不可变回执）。 |
| **🟡 Tier 2：单项勾选分诊区**<br>*(Quick Pick Triage)* | 1. 推荐了 3~5 条候选链接需择优；<br>2. 或跨 2~3 个领域需确认边界；<br>3. 或只有分类建议、链接不确定。 | 琥珀色徽章<br>`[🟡 需勾选取舍]` | **渐进式三级快捷按钮（平均 5 秒/条）**：<br>不用手工编辑 JSON，直接提供三个颗粒度的决策按钮：<br>• **[A. 批准全套（分类+勾选链接）]**<br>• **[B. 仅批分类，拒绝全部链接]**（最常见减负路径：分类是对的，但链接不想连，1 键搞定！）<br>• **[C. 全部跳过/稍后]** |
| **🔴 Tier 3：安全弃权与消歧区**<br>*(Abstain & Disambiguate)* | 1. **空候选/无匹配（`domains: []`, `links: []`）**；<br>2. 命中负向词被拦截（如画作《冷链》）；<br>3. 出现同名异义候选或原文已被修改（`conflict`）。 | 灰蓝色/红色徽章<br>`[⚪ 安全留白]`<br>`[🔴 版本冲突]` | **允许“合法留白（Graceful Abstention）”**：<br>对于没有任何匹配领域的日常随感，系统直接建议**“仅作为独立灵感保存（0 领域 / 0 链接）”**，一键将 `ai_status` 转为 `approved`（或 `deferred`），**绝不逼迫用户为了完成审核而去发明一个新分类**。 |

#### 机制三：负向排除词与拒绝回执闭环（越用越准的免审飞轮）
**[已验证事实]** 参照 `System/taxonomy.json` 中 `T-0008 (冷链物流)` 的 `negative: ["画作", "配色", "油画", "展览作品", "诗歌意象"]` 设计：
- 当用户在审核中心点击 **`[🚫 拒绝此链接]`** 并选填一个简短词（如“画作”）时，该拒绝原因不仅写入 `Receipts/<receipt_id>.json`，还可在每周词表维护时一键追加到该主题的 `negative` 排除列表；
- 当用户手动输入某个高频日常表达（如“没钱发工资”）并关联到 `T-0006 (现金流)` 时，可将该表达加入 `triggers` 列表。
- **效果**：随着使用时间推移，**同样类型的语义误连永远不会第二次出现在审核中心**，Tier 1 高置信免纠结比例持续上升。

#### 机制四：新主题“准入缓冲池（Topic Staging Pool）”——拒绝逐条审批新标签
- **问题**：如果每条笔记 AI 都提议 2 个新标签，用户每次都要思考“这个新标签要不要放进全局词典？”，认知负担极高。
- **方案**：单条笔记审核时，**只审批已有受控词表（`approved_topic_ids`）**。AI 提出的任何新主题草案（`topic_suggestions`）自动静默转入独立的 **`System/topic_staging_pool.json`（新词候审池）**，不在单条灵感审核时打断用户。只有当某个新候选词在池中**累计出现 ≥ 3 次**时，才在周末词表维护面板提醒用户：“`储能套利` 已在 3 条独立笔记中出现，是否正式分配 `T-0009` 纳入受控词表？”

#### 机制五：键盘流与原生 URI / 最小 TS 适配层平滑演进路径
- **Phase 1 起步（零插件基线）**：通过 `Bases/审核队列.base` 查看待审列表，配合桌面辅助批处理命令（支持按前缀短码或批量标志一键审批高置信条目）。
- **Phase 1+ 演进（最小 TypeScript 内部审核面板，符合 `ARCHITECTURE_V0.1.md` 退路约定）**：若实测命令行切换摩擦高于每天 2 分钟，仅针对 `Reviews/*.json` -> `Receipts/*.json` 这一步开发一个 `< 300 行` 的极简本地 TypeScript 视图（或带 `obsidian://kos-review` 协议的本地轻量面板），支持纯键盘流：
  - `J` / `K`：上下切换待审灵感
  - `Space` / `Enter`：批准当前高亮提案（写回执并原子更新）
  - `C`：**仅批准领域与主题分类，忽略所有推荐链接（Approve Classification Only）**
  - `1`–`5`：数字键直接切换第 1~5 条候选链接的勾选状态
  - `D`：推迟/保持纯原文留白（Defer / Keep Raw）

---

## 8. 具体页面布局、交互流程、视觉规范、实现方式与验收标准

### 8.1 视觉设计规范（Visual Design System & Tokens）

我们严格遵循 **“色彩即语义、排版即层级、零无用装饰”** 的设计准则，所有样式均基于 Obsidian 原生 CSS 变量扩展，完美自适应 **浅色模式（Light Mode）** 与 **深色模式（Dark Mode）**。

#### 8.1.1 语义色彩规范（Semantic Color Palette）

| 语义维度 | 枚举值 / 对象 | 视觉色相（Light / Dark 自适应） | 图标与徽章前缀 | 认知传达目的 |
|---|---|---|---|---|
| **五类知识对象**<br>(`type`) | `idea` (灵感) | 琥珀金 (`--color-yellow` / `#d97706`) | `💡 灵感` | 轻量、随时捕获的原始火花 |
| | `question` (问题) | 探索橙 (`--color-orange` / `#ea580c`) | `❓ 问题` | 驱动后续查证与思考的开放疑问 |
| | `concept` (概念) | 靛青蓝 (`--color-blue` / `#2563eb`) | `💠 概念` | 本人已理解并可复述的稳定知识节点 |
| | `source` (来源) | 典藏青 (`--color-cyan` / `#0891b2`) | `📚 来源` | 绑定外部书籍、论文、视频 `asset_id` 的证据卡 |
| | `research` (研究) | 哲思紫 (`--color-purple` / `#7c3aed`) | `🔬 研究` | 含假设、正反证据与实验的深度课题 |
| **事实核实状态**<br>(`verification`) | `unverified` (未核实) | 中性灰虚线框 (`--text-muted`) | `⚪ 未核实` | **默认安全态**：提醒读者此条尚未经证据核验 |
| | `supported` (有据支持) | 翠绿实线框 (`--color-green` / `#16a34a`) | `🟢 已核实` | 仅限人工核对 `source_ref` 与页码证据后点亮 |
| | `disputed` (存在争议) | 警示红实线框 (`--color-red` / `#dc2626`) | `🔴 存争议` | 存在反例或相互矛盾的文献证据，需重点审视 |
| **个人掌握程度**<br>(`understanding`) | `not_assessed` (未评估) | 浅灰圆点 (`#9ca3af`) | `◯ 未自测` | 仅收集或刚获批，本人尚未输出解释 |
| | `can_explain` (能解释) | 湖蓝半实心 (`#0284c7`) | `◐ 能复述` | 已用自己语言写下解释与边界条件 |
| | `can_apply` (能应用) | 翡翠绿全实心 (`#059669`) | `● 能应用` | 已在实际项目、研究或复盘中成功运用 |
| **AI 处理状态**<br>(`ai_status`) | `pending` / `review` | 柔和琥珀色 (`#f59e0b`) | `⏳ 待审` | 处于收件箱或提案已生成待人工裁决 |
| | `approved` | 低调灰绿 (`#10b981`) | `✓ 已入库` | 已生成不可变回执并接入世界地图 |
| | `conflict` | 高亮珊瑚红 (`#ef4444`) | `⚠️ 冲突` | 原文或候选版本变更，拦截旧提案防覆盖 |

#### 8.1.2 字体与排版层级规范（Typography & Spatial Scale）
- **正文阅读字体（`--font-text`）**：优先使用系统高可读无衬线字体栈 `"HarmonyOS Sans SC", "PingFang SC", "Microsoft YaHei UI", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`（兼顾 Windows ClearType 与鸿蒙屏幕渲染）。
- **UUID / 哈希 / 定位锚点等宽字体（`--font-monospace`）**：`"JetBrains Mono", "Cascadia Mono", Consolas, monospace`，字号设为 `0.82em`，降低机器标识对正文阅读的视觉干扰。
- **双轨行宽策略（Dual-Width Measure）**：
  - **普通笔记（沉浸阅读与写作）**：维持 `680px–740px`（每行约 35–42 个汉字），降低眼球横向扫视疲劳；
  - **仪表盘 / 世界地图 / 审核中心（通过 `cssclasses: [kos-wide]` 触发）**：放宽至 `1280px`（占满 92% 视口宽度），充分展现多列网格与 Bases 表格。

#### 8.1.3 正文内部结构三区视觉隔离规范（Content Zone Separation）
在任何一篇深化后的笔记中，通过原生标题与原生 Callout 严格区分三个认识论区域，**一眼看穿哪句是本人原话、哪句是外部引文、哪句是个人理解**：
1. **原始记录区（顶部无装饰正文）**：紧随 YAML Frontmatter 之后，100% 保持首次捕获时的原话字节（受 `input_hash` 保护）。
2. **外部证据与来源摘录区**：统一使用 `> [!quote] 来源证据 (Source Evidence)` Callout，内含 `[[<source_uuid>|来源标题]]` 及精确页码/时间戳定位。
3. **本人理解与反例区**：统一使用 `## 我的理解` 或 `> [!tip] 我的解释与适用边界`，由用户亲手撰写（AI 绝不代写此区）。

---

### 8.2 核心端到端交互流程（End-to-End Interaction Flows）

```mermaid
flowchart TB
    subgraph FlowA["流程 A：手机/桌面 10秒捕获 → 桌面批审 → 多领域归位"]
        A1["1. 路上突发疑问:<br/>“峰谷电价会改变储能安装意愿吗？”"] --> A2["2. 点击[记一条灵感]<br/>写入 Inbox/<UUID>.md<br/>(domains:[], ai_status:pending)"]
        A2 --> A3["3. 桌面运行批处理 propose<br/>生成 Reviews/<UUID>.json<br/>(提议 D05/D07 + T-0003 + 候选链接)"]
        A3 --> A4["4. 审核中心扫视确认<br/>一键批准 -> 写入 Receipts/<UUID>.json<br/>原子更新 YAML (ai_status:approved)"]
        A4 --> A5["5. 自动同时出现在<br/>D05.base 与 D07.base 及灵感卡片墙"]
    end

    subgraph FlowB["流程 B：从碎片问题深化为第二大脑概念与个人研究院课题"]
        A5 --> B1["6. 每日再发现队列唤醒该问题<br/>用户查阅关联的《电价制度》来源卡"]
        B1 --> B2["7A. 选择[写我的理解]<br/>新建 Notes/<Concept-UUID>.md<br/>写下本人解释与反例 (understanding: can_explain)"]
        B1 --> B3["7B. 选择[立项为研究课题]<br/>新建 Notes/<Research-UUID>.md 或 .canvas<br/>列出可证伪假设、测量指标与正反证据"]
        B2 & B3 --> B4["8. 显式写入 related: [[<原问题UUID>|原问题]]<br/>形成从灵感到成果的完整追溯链"]
    end
```

---

### 8.3 具体工程实现方式（可直接部署的 CSS Snippet 与 Base 配置）

#### 8.3.1 模块化 CSS Snippet：`.obsidian/snippets/kos-ux-layout.css`
**[设计方案]** 以下 CSS Snippet 严格控制在 **120 行以内**，仅使用标准 CSS Grid 与 Obsidian 官方 CSS 变量，**不劫持任何全局 DOM 结构，仅在带有 `kos-wide` 或特定 `[!kos-...]` Callout 的页面生效**，且内置 `@media (max-width: 768px)` 移动端单列自适应降级：

```css
/* ==========================================================================
   Knowledge OS Functional UX Snippet (kos-ux-layout.css)
   Purpose: Wide dashboards, responsive 3-col / 12-domain grids, and semantic badges
   Constraint: Pure CSS Grid + Official Obsidian Variables, Mobile-First Responsive
   ========================================================================== */

/* 1. 仪表盘与世界地图宽屏模式 (仅在 frontmatter 声明 cssclasses: [kos-wide] 时生效) */
.markdown-source-view.kos-wide,
.markdown-preview-view.kos-wide {
  --file-line-width: 1240px;
}

/* 2. 首页顶部三栏脉冲卡片网格 (> [!kos-grid-3]) */
.callout[data-callout="kos-grid-3"] {
  background: transparent;
  border: none;
  padding: 0;
  margin: 0.5rem 0 1.25rem 0;
}
.callout[data-callout="kos-grid-3"] > .callout-title {
  display: none;
}
.callout[data-callout="kos-grid-3"] > .callout-content {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}
.callout[data-callout="kos-grid-3"] > .callout-content > .callout {
  margin: 0;
  height: 100%;
  border-radius: 8px;
  border: 1px solid var(--background-modifier-border);
  box-shadow: none;
}

/* 3. 十二领域世界地图 4×3 紧凑视口矩阵 (> [!kos-domain-grid]) */
.callout[data-callout="kos-domain-grid"] {
  background: transparent;
  border: none;
  padding: 0;
}
.callout[data-callout="kos-domain-grid"] > .callout-title {
  display: none;
}
.callout[data-callout="kos-domain-grid"] > .callout-content > ul {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  list-style: none;
  padding-left: 0;
  margin: 0;
}
.callout[data-callout="kos-domain-grid"] > .callout-content > ul > li {
  background-color: var(--background-secondary);
  border: 1px solid var(--background-modifier-border);
  border-left: 4px solid var(--interactive-accent);
  border-radius: 6px;
  padding: 10px 12px;
  font-size: 0.88em;
  line-height: 1.45;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}
.callout[data-callout="kos-domain-grid"] > .callout-content > ul > li:hover {
  border-color: var(--interactive-accent);
  background-color: var(--background-primary-alt);
}

/* 4. 移动端与窄屏分屏响应式自动降级 (<= 900px 转为双列, <= 640px 转为单列大触控区) */
@media (max-width: 900px) {
  .callout[data-callout="kos-grid-3"] > .callout-content {
    grid-template-columns: 1fr;
  }
  .callout[data-callout="kos-domain-grid"] > .callout-content > ul {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 640px) {
  .callout[data-callout="kos-domain-grid"] > .callout-content > ul {
    grid-template-columns: 1fr;
  }
  .callout[data-callout="kos-domain-grid"] > .callout-content > ul > li {
    min-height: 48px;
    padding: 12px 14px;
    font-size: 0.95em;
  }
}
```

#### 8.3.2 跨学科世界地图多视图配置：`Bases/世界地图.base` 升级方案

```json
{
  "filters": {
    "and": [
      "ai_status == \"approved\""
    ]
  },
  "properties": {
    "type": { "displayName": "知识类型" },
    "statement_kind": { "displayName": "语句性质" },
    "domains": { "displayName": "领域 (D01-D12)" },
    "topics": { "displayName": "受控主题" },
    "verification": { "displayName": "事实核实" },
    "understanding": { "displayName": "掌握程度" },
    "related": { "displayName": "关联知识" }
  },
  "views": [
    {
      "type": "table",
      "name": "🌐 按十二领域分组",
      "groupBy": "domains",
      "order": [
        "file.name",
        "type",
        "domains",
        "topics",
        "verification",
        "understanding",
        "related"
      ]
    },
    {
      "type": "cards",
      "name": "🗂️ 领域知识卡片墙",
      "groupBy": "domains",
      "order": [
        "file.name",
        "type",
        "topics",
        "verification",
        "understanding"
      ]
    },
    {
      "type": "table",
      "name": "🏷️ 按五维受控主题分组",
      "groupBy": "topics",
      "order": [
        "file.name",
        "type",
        "domains",
        "verification",
        "related"
      ]
    },
    {
      "type": "table",
      "name": "🧠 待复述与深化概念",
      "groupBy": "understanding",
      "order": [
        "file.name",
        "type",
        "domains",
        "understanding",
        "verification"
      ]
    }
  ]
}
```

---

### 8.4 可量化的 UX 与产品验收标准（Acceptance Criteria Matrix）

严格对齐 `ACCEPTANCE.md` 与 `PRODUCT_REQUIREMENTS_V0.1.md`，所有交互设计必须通过以下 **8 项可证伪、可测量的硬性验收门槛**：

| 验收编号 | 验收维度 | 量化目标与操作门槛 | 验证与测试方法（实验库 `Knowledge-OS-Lab` 走查） | 当前状态声明 |
|---|---|---|---|---|
| **UX-AC01** | **零分类极速捕获** | 捕获时必填分类/标签/目录项为 **0**；常用入口从点击到持久落盘目标 **≤ 10 秒**（操作步数 **≤ 3 步**）。 | 在独立实验库记录 5 条等长合成短句，测量冷/热启动及输入保存总耗时；断网强退重开验证原文 100% 存在。 | 桌面 CLI/模板已就绪；**鸿蒙真机耗时待实测**。 |
| **UX-AC02** | **零文件夹依赖导航** | 在**完全折叠/关闭左侧 `Files` 文件树**的情况下，用户能完成 100% 的日常任务（捕获、待审查看、跨领域查找、深化研究）。 | 走查测试：关闭文件树面板，仅凭 `Home.md`、十二领域页、`.base` 视图与 `Ctrl+O` / `Search` 找回任意指定记录。 | 已在 `vault-lab-template` 结构上验证可行。 |
| **UX-AC03** | **多归属单一权威实体** | 同一条跨领域笔记（如 `D05` + `D07`）从两个领域入口打开，**100% 指向同一 `id`（UUIDv4）与同一物理文件**，零重复拷贝。 | 在 `D05.base` 与 `D07.base` 中分别点击《峰谷电价》或《电力供应》，校验打开文件的 `id` 与 SHA-256。 | **已通过合成契约测试**（`verify_research.py`）。 |
| **UX-AC04** | **审核减负与防误连** | Tier 1 高置信提案支持一键/批量快速确认（单条审阅耗时 **≤ 5 秒**）；支持“仅批分类、一键拒绝全部链接”；伪造目标或负向词误连写入率为 **0%**。 | 使用含“盈利没钱发工资（同义触发）”与“画作《冷链》（负向拦截）”的 26 条合成样本走查审批与回执生成。 | **核心拦截逻辑已通过 278 项防错测试**；真机审核耗时待用户走查。 |
| **UX-AC05** | **原文与认识论护栏** | 审批前后笔记正文原文字节 SHA-256 一致率 **100%**；AI 自动将 `verification` 改为 `supported` 或代填 `understanding` 的次数为 **0**。 | 对比 `Inbox/<UUID>.md` 审批前后的 `body` 字节流；检查所有 `Reviews/*.json` 的 `verification` 字段。 | **已通过契约测试（26/26 原文字节不变）**。 |
| **UX-AC06** | **优雅卸载与可移植性** | 禁用所有 CSS Snippets、关闭所有社区插件（Restricted Mode），甚至用普通文本编辑器打开 Vault，所有笔记、双链别名与回执 **100% 可读、无乱码或破损 HTML**。 | 在 Obsidian 开启安全模式并移除 `.obsidian/snippets/`，检查 `Home.md`、`世界地图.md` 与各 `<UUID>.md` 的可读性。 | 满足设计约束（纯 Markdown + 原生 Callout + JSON）。 |
| **UX-AC07** | **异常与冲突可见性** | 当原文被修改、候选目标被删或双端产生同步冲突时，系统 **100% 拦截旧提案发布** 并给出明确的人类可读下一步提示，零静默覆盖。 | 在生成 `Reviews/<UUID>.json` 后手动修改笔记正文 1 个字符，再执行 `review <UUID> --yes`，验证是否准确报错拦截。 | **已通过 `vault_core.py` 原子写入与版本重验测试**。 |
| **UX-AC08** | **鸿蒙移动端诚实分级** | 在真机实测完成前，所有鸿蒙端同步、插件与快捷入口必须维持“待实测”标识，且降级路径（本地 UTF-8 文本捕获 + 手动/局域网受控导入去重）100% 可跑通。 | 按照 `R07-ux.md` 与 `R08-safety.md` 走查脚本，在用户确认具体鸿蒙机型与系统版本后逐项实测打勾。 | **待真机实测（严禁提前宣称通过）**。 |

---

## 9. 25 个真实参考产品、主题、插件与开源项目权威清单

以下汇总本报告调研引用的 **25 个真实、可核查的产品、官方规范、社区主题、CSS 项目、插件与开源工程**，每一项均附带官方链接、许可证/性质及对 Knowledge OS 的具体借鉴价值：

| 序号 | 名称 | 类别 | 官方链接 / 源码仓库 | 许可证 / 性质 | 对 Knowledge OS 的核心借鉴价值与采用决策 |
|---:|---|---|---|---|---|
| **01** | **Obsidian Bases** | 官方核心能力 | [help.obsidian.md/bases](https://help.obsidian.md/bases) · [Syntax](https://help.obsidian.md/bases/syntax) | 官方内置核心功能 | **【核心基座】** 原生 `.base` 文件直接提供 `table` 与 `cards` 双视图、属性分组（`groupBy`）与公式，替代高风险 DataviewJS 构建灵感卡片墙、审核队列与十二领域视图。 |
| **02** | **Obsidian Properties** | 官方核心能力 | [help.obsidian.md/properties](https://help.obsidian.md/properties) | 官方内置核心功能 | **【核心基座】** 确立单层扁平 YAML 属性标准（`id`, `type`, `domains`, `topics`, `verification`, `understanding`, `ai_status`），保障全库类型一致与原生 UI 渲染。 |
| **03** | **JSON Canvas 1.0** | 开放格式规范 | [jsoncanvas.org](https://jsoncanvas.org/) · [obsidianmd/jsoncanvas](https://github.com/obsidianmd/jsoncanvas) | `MIT` (开放标准) | **【核心基座】** 个人研究院与跨学科空间思考的开放白板格式；规范要求关键节点必须绑定 `type: "file"`（指向 `<UUID>.md`）以进入双向链接索引。 |
| **04** | **Kepano's Obsidian Vault** | 标杆 Vault 架构 | [stephango.com/vault](https://stephango.com/vault) · [kepano/kepano-obsidian](https://github.com/kepano/kepano-obsidian) | `MIT` / 公开指南 | **【架构借鉴】** Obsidian CEO 的扁平目录 + 属性分类 + Bases 动态聚合范式，直接支撑本项目“弱化物理文件夹、按稳定属性聚合成图”的信息架构。 |
| **05** | **Dashboard++** | 标杆 Vault & CSS | [TfTHacker/DashboardPlusPlus](https://github.com/TfTHacker/DashboardPlusPlus) | 开源示例库 | **【交互与视觉借鉴】** 用最简单的标准 Markdown 无序列表配合几十行 CSS Grid 渲染高密度多列导航看板，零 JS 依赖、100% 文本可移植。 |
| **06** | **Minimal Theme** | Obsidian 社区主题 | [kepano/obsidian-minimal](https://github.com/kepano/obsidian-minimal) | `MIT` | **【首选推荐主题】** 极简、克制、高对比度，原生支持 `wide` 宽屏类与卡片化表格，完美契合“不以装饰代替体验”的视觉原则。 |
| **07** | **Modular CSS Layout (MCL)** | 模块化 CSS Snippets | [efemkay/obsidian-modular-css-layout](https://github.com/efemkay/obsidian-modular-css-layout) | `MIT` | **【CSS 实现借鉴】** 利用原生 Callout（`> [!multi-column]`）实现响应式多栏仪表盘与画廊卡片，卸载 CSS 后优雅退化为普通 Markdown 引用块。 |
| **08** | **AnuPpuccin Theme** | Obsidian 社区主题 | [AnubisNekhet/AnuPpuccin](https://github.com/AnubisNekhet/AnuPpuccin) | `GPL-3.0` | **【视觉色板参考】** 借鉴其柔和护眼的 Catppuccin 语义配色与自定义 Callout 头部设计，用于区分五类知识对象与三种事实核实状态。 |
| **09** | **ITS Theme** | Obsidian 社区主题 | [SlRvb/Obsidian--ITS-Theme](https://github.com/SlRvb/Obsidian--ITS-Theme) | `GPL-3.0` | **【版式参考】** 借鉴其维基百科式的紧凑右侧信息栏（Infobox）与高信息密度学术排版经验。 |
| **10** | **Heptabase** | 标杆 PKM 产品 | [heptabase.com](https://heptabase.com/) | 商业软件 (参考 UX) | **【核心 UX 借鉴】** 借鉴其“左侧卡片抽屉 → 右侧白板空间聚类”以及“PDF/来源双栏对照摘录”的深度研究体验，转译为 Obsidian 双栏分屏 + Canvas。 |
| **11** | **Tana** | 标杆 PKM 产品 | [tana.inc](https://tana.inc/) | 商业软件 (参考 UX) | **【核心 UX 借鉴】** 借鉴其“日常流零分类捕获 + Supertags 结构化属性注入”思想，转译为“10 秒 UUID 原文捕获 + 桌面批处理自动提议 YAML Schema”。 |
| **12** | **Capacities** | 标杆 PKM 产品 | [capacities.io](https://capacities.io/) | 商业软件 (参考 UX) | **【核心 UX 借鉴】** 借鉴其“面向对象（Object-based）取代文件夹树”与“行内胶囊 / 网格卡片 / 详情页”三级视觉密度设计。 |
| **13** | **Anytype** | 标杆开源 PKM | [anytype.io](https://anytype.io/) · [anyproto/anytype-ts](https://github.com/anyproto/anytype-ts) | 自定义开源许可 | **【架构与 UX 借鉴】** 借鉴其 `Object - Relation - Set` 数据模型与本地优先（Local-First）隐私设计，对应本项目的“实体笔记 - 四类有向关系 - Bases 集合”。 |
| **14** | **Notion** | 标杆工作台产品 | [notion.so](https://www.notion.so/) | 商业软件 (参考 UX) | **【核心 UX 借鉴】** 借鉴其“同一数据源在同一视口内切换 Table / Gallery / Grouped 视图选项卡”的交互，直接用原生 `.base` 的 `views` 数组实现；同时以 Notion 过度装修为戒。 |
| **15** | **Logseq** | 标杆开源大纲 PKM | [logseq.com](https://logseq.com/) · [logseq/logseq](https://github.com/logseq/logseq) | `AGPL-3.0` | **【核心 UX 借鉴】** 借鉴其“打开即写”的零决策入口与页面底部的 Linked / Unlinked References 上下文内联回溯机制。 |
| **16** | **Readwise & Reader** | 标杆阅读与回顾产品 | [readwise.io](https://readwise.io/) | 商业软件 (参考 UX) | **【核心 UX 借鉴】** 借鉴其 Daily Review（每日定量微回顾队列）与全键盘快捷键分诊流（`J/K` 移动、一键归档/深化），用于设计审核中心与历史灵感再发现。 |
| **17** | **QuickAdd** | Obsidian 社区插件 | [chhoumann/quickadd](https://github.com/chhoumann/quickadd/tree/2.33.3) | `MIT` (`v2.33.3`) | **【Phase 1+ 备选增强】** 快速捕获宏与命令链；V0.1 优先用原生模板 + 单文件 `<UUID>.md` 捕获，仅在原生路径达不到 10 秒目标时于实验库实测引入。 |
| **18** | **Homepage** | Obsidian 社区插件 | [mirnovov/obsidian-homepage](https://github.com/mirnovov/obsidian-homepage) | `MIT` | **【Phase 1+ 备选增强】** 支持桌面端启动自动打开 `Home.md` 控制台、移动端启动自动打开快速捕获页；V0.1 可用原生固定标签页（Pin Tab）+ Workspaces 零插件实现。 |
| **19** | **Omnisearch** | Obsidian 社区插件 | [scambier/obsidian-omnisearch](https://github.com/scambier/obsidian-omnisearch) | `GPL-3.0` | **【交互参考 / 按需备选】** 单框即时 BM25 模糊搜索交互极佳；Knowledge OS 将其交互理念结合本地 Python `SQLite FTS5` 引擎，实现跨 Vault 与库外 TB 级资产的统一检索。 |
| **20** | **Hover Editor** | Obsidian 社区插件 | [nothingislost/obsidian-hover-editor](https://github.com/nothingislost/obsidian-hover-editor) | `MIT` | **【交互参考 / 桌面备选】** 悬浮小窗预览与编辑关联笔记；V0.1 直接利用 Obsidian 原生 **Page Preview** 在审核中心悬停核对候选目标全文。 |
| **21** | **Switcher++** | Obsidian 社区插件 | [darlal/obsidian-switcher-plus](https://github.com/darlal/obsidian-switcher-plus) | `MIT` | **【桌面备选加速器】** 增强 `Ctrl+O` 快速切换器，支持按标题段落、书签、工作区与关联笔记极速跳转，进一步消灭文件夹翻找操作。 |
| **22** | **Style Settings** | Obsidian 社区插件 | [community-archive/obsidian-style-settings](https://github.com/community-archive/obsidian-style-settings) | `MIT` | **【视觉配置参考】** 为 CSS Snippets 与主题提供可视化开关界面；本项目的 `kos-ux-layout.css` 采用零配置自适应设计，不强制依赖此插件。 |
| **23** | **PDF++** | Obsidian 社区插件 | [RyotaUshio/obsidian-pdf-plus](https://github.com/RyotaUshio/obsidian-pdf-plus/tree/0.40.31) | `MIT` (`v0.40.31`) | **【Phase 2 桌面精读可选】** 不修改原 PDF 文件，将高亮坐标与摘录以标准 Markdown 引用块写入 `type: source` 来源笔记，卸载插件后摘录依然 100% 可读。 |
| **24** | **Zotero & Zotero Integration** | 开源文献库与插件 | [zotero/zotero](https://github.com/zotero/zotero) · [mgmeyers/obsidian-zotero-integration](https://github.com/mgmeyers/obsidian-zotero-integration/tree/3.2.1) | `AGPL-3.0` / `GPL-3.0` | **【核心外部协同】** 学术论文与重度 PDF 由桌面 Zotero 10 管理，元数据与高亮批注同步为 Obsidian 内的 `Sources/<UUID>.md`，实现“库外存大文件、库内做知识联结”。 |
| **25** | **W3C SKOS & Docling** | 国际标准与开源解析引擎 | [W3C SKOS Reference](https://www.w3.org/TR/skos-reference/) · [docling-project/docling](https://github.com/docling-project/docling) | W3C 标准 / `MIT` | **【底层数据与检索支撑】** 用轻量 SKOS 词表（`prefLabel`/`altLabel`/`triggers`/`negative`）支撑零幻觉自动分类与同义词召回；用 Docling 将库外精读 PDF 解析为带页码锚点的 Markdown 供检索。 |

---

## 10. 总结与 Phase 1 实验版落地路线图

1. **立即生效（零代码改动、零社区插件）**：
   - 将本报告第 4.1.3 节的 `Home.md`、第 5.2 节的 `Bases/灵感宇宙.base`、第 8.3.1 节的 `kos-ux-layout.css` 与第 8.3.2 节的 `Bases/世界地图.base` 放入独立实验库 `Knowledge-OS-Lab`；
   - 默认折叠左侧 `Files` 文件夹树，启用 `Bookmarks` 书签栏与 `Page Preview` 悬停预览。
2. **真机走查与基线测量（Phase 1 关卡 G2–G5）**：
   - 在 Windows 桌面走查 26 条合成灵感的“三色置信度分层审核”，实测单条平均审核耗时与误连拦截率；
   - 待用户确认鸿蒙手机具体机型与系统版本后，按第 4.2.1 节的“三级渐进降级方案”实测冷热启动捕获耗时与离线恢复。
3. **按需渐进增强（仅在实测证明存在瓶颈时触发）**：
   - 若桌面 CLI 审核切换摩擦高于预期，开发 `< 300 行` 的极简本地 TypeScript 审核面板（复用同一 `Reviews/*.json` → `Receipts/*.json` 协议）；
   - 保持权威数据永远留在纯净的 `<UUID>.md`、`taxonomy.json` 与 `Receipts/*.json` 中，确保 Knowledge OS 成为一套真正能陪伴用户 20 年以上的个人知识基础设施。
