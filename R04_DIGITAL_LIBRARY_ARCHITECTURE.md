# 专项研究 R04：大规模个人数字图书馆与知识资产架构报告

- **文档编号**：`R04_DIGITAL_LIBRARY_ARCHITECTURE`
- **版本**：V1.0（面向开发团队技术选型与工程实施）
- **编制日期**：2026-11-27
- **项目归属**：Knowledge OS（基于 Obsidian 的长期个人知识操作系统）
- **关联文档**：[PROJECT.md](PROJECT.md) · [ARCHITECTURE_V0.1.md](docs/ARCHITECTURE_V0.1.md) · [DATA_STANDARD_V0.1.md](docs/DATA_STANDARD_V0.1.md) · [R03-obsidian.md](docs/research/R03-obsidian.md) · [R04-library.md](docs/research/R04-library.md) · [R08-safety.md](docs/research/R08-safety.md) · [R09-asset-audit.md](docs/research/R09-asset-audit.md) · [R10-reuse.md](docs/research/R10-reuse.md)

---

## 0. 执行摘要与核心架构原则

### 0.1 背景与硬件资源盘点

本项目旨在以 **Obsidian** 为核心知识交互入口，构建一套能够长期演进、跨桌面（Windows）与移动端（用户确认为鸿蒙 OS）使用的大规模个人数字图书馆与知识资产管理系统。根据本机环境预检（[ENVIRONMENT.md](docs/ENVIRONMENT.md)）与已授权目录只读审计（[ASSET_AUDIT.md](docs/ASSET_AUDIT.md)），当前已确认的硬件与资源边界如下：

| 资源类别 | 现有配置 / 实测基线 | 架构角色定位与限制说明 |
|---|---|---|
| **GPU 计算** | NVIDIA GeForce RTX 5070 Ti（16GB GDDR7 级显存） | 本地高吞吐 OCR、版面解析（Docling/MinerU）、音视频转录（Whisper）、本地 Embedding 与 Cross-Encoder Rerank 的核心算力引擎 |
| **系统内存** | 48GB DDR5（WMI 实测 `50,958,012,416 B` $\approx 47.46\text{ GiB}$） | 足以支撑百万级分块（Chunks）的内存缓存、SQLite FTS5 + 向量混合索引并发构建，以及多模态批处理管道 |
| **本地热/温存储** | 4TB SSD + 2TB SSD（共 6TB NVMe/SATA 闪存） | 存放 Obsidian 核心库（Vault）、SQLite 资产注册表、派生解析缓存、活跃文献库（Zotero/Calibre）、近期在学视频课程 |
| **本地冷存储** | 4TB 机械硬盘（HDD） | 存放归档视频课程、历史数据集、原始网页归档包、以及 `restic` 本地加密版本化备份仓库 |
| **云端远端冷存储** | 11TB 百度网盘会员 | **仅作异地加密冷备与不常访问的巨型原始归档层**。不假设其提供可靠实时同步或官方开放个人自动化 API，不挂载为热写工作盘 |
| **大模型与订阅** | ChatGPT Plus、Gemini Pro、充裕国产大模型 API | 公开/合成资料可经网关调用远程高阶模型；**私人数据默认 100% 本地处理**，绝不自动外发第三方 API |
| **终端设备** | Windows 桌面工作站（Python 3.12.14 / Node v25.2.1 / Git 2.55）+ 鸿蒙 OS 手机 | 桌面是**唯一重度资料处理与资产索引写入端**；手机负责灵感捕获、已发布 Markdown 来源卡查阅与按需轻量阅读 |

> [!IMPORTANT]
> **实证数据提醒（来自 R09 只读资产审计）**：在已盘点的样本资源目录（2,838 个文件，1.11 GiB）中，仅 `PNG`（425 MB）、`7z`（290 MB）和 `MP4`（253 MB）三类二进制文件就占用了 **81.5%** 的逻辑字节，而 505 个 `Markdown` 文件仅占 **3.47 MB（0.29%）**。同时发现了 270 组（涉及 975 个文件）同大小重复候选。这直接证明：**绝不能将大型原始二进制资产放入 Obsidian Vault 同步流**，必须实行「原始二进制资产」与「Markdown 知识笔记」的严格物理分离。

### 0.2 核心架构决断（The 7 Golden Rules）

1. **笔记与原件物理分离（Vault-Asset Decoupling）**：Obsidian Vault 仅保存纯文本 Markdown（含来源笔记 `type: source`）、Canvas 和极少量必要内联示意图（总容量控制在 1GB 以内以适配跨端快速同步）；TB 级电子书、PDF、视频、音频、数据集一律保存在库外受管存储池（External Managed Asset Pool）。
2. **薄索引与按需纳管（Thin Indexing & Progressive Onboarding）**：拒绝在第一天对 10TB+ 历史网盘资料做全量 OCR 或全量向量化。只对进入管线的资产建立轻量级元数据登记（Asset Registry），仅在「被引用、被检索、或在学精读」时触发深度解析与生成 Obsidian 来源笔记。
3. **稳定双层标识体系（Work ID + Asset UUID + SHA-256）**：用 `work_id` 聚合同一作品的不同版本/格式（如同一本书的 EPUB 与扫描 PDF），用 `asset_id`（UUIDv4）唯一标识一个逻辑资料实体，用 `sha256` 校验物理字节完整性与精确去重。
4. **逻辑根路径映射（Logical Root Mapping）**：任何 Markdown 笔记中**严禁出现 `E:\Books\foo.pdf` 等 Windows 绝对路径**。统一使用 `asset://<asset_id>` 或逻辑根相对路径（如 `{calibredb_main}/Author/Book.epub`），由各设备本地的 `roots.local.json` 解析，手机端对无本地副本的大文件优雅降级展示「位置摘要 + 离线不可打开提示 + 解析正文摘录」。
5. **专业工具各司其职（Best-of-Breed Tool Delegation）**：学术文献与 PDF 标注归 **Zotero**，出版级电子书归 **Calibre**，扫描件/票据归档可选 **Paperless-ngx**（或轻量本地 OCR 管道），音视频与大文件留在按规范组织的本地文件树。Knowledge OS 通过只读适配器（Adapters）提取它们的元数据，而不是重写一个大一统播放器或阅读器。
6. **强制溯源的本地优先 AI 检索（Citation-Enforced Local-First RAG）**：采用 `SQLite FTS5 (BM25 + 中文分词/别名扩展)` + `本地向量检索 (BGE-M3)` + `本地重排 (BGE-Reranker-v2-m3)` 的两阶段混合检索架构。所有 AI 派生摘要、分类建议、关联推荐必须附带精确到 `asset_id + 页码/章节/时间戳 + 字符偏移/原文哈希` 的证据锚点（Evidence Anchor），并经人工批准回执（Approval Receipt）方可写入正式笔记属性。
7. **3-2-1-1-0 备份与隐私防线（Zero-Trust Privacy & Backup）**：同步（Obsidian Sync / Syncthing）绝不等于备份。核心知识库与资产注册表每日通过 `restic` 进行本地 HDD 版本化快照，并加密推送到百度网盘冷备；未脱敏私人资料严禁出站。

---

## 1. 现有工具与技术生态调查

### 1.1 个人数字图书馆与资料管理工具深度对比

针对任务 1 的要求，我们对主流开源及成熟个人数字图书馆、文献管理与媒体服务器进行了基于官方文档与源码仓库的核查（核查基准日期：2026-11-27）：

| 工具名称 | 最新核实版本 / 许可证 | 核心定位与优势格式 | 存储与数据库机制 | 跨端与移动端能力 | Knowledge OS 适配定位与边界警告 |
|---|---|---|---|---|---|
| **Zotero** | `10.0.9` (2026-11-10)<br>`AGPL-3.0` | **学术文献、研究报告、长篇 PDF、网页快照**。强大的浏览器抓取（Zotero Connector）、DOI/ISBN 自动元数据补全、内置 PDF/EPUB/HTML 阅读器与高亮批注提取。 | 本地 `zotero.sqlite` + `storage/` 目录（或 Linked Files 外部链接文件）。 | Windows/macOS/Linux 桌面端；官方提供 iOS 与 Android 客户端（注：**移动端不支持打开 Linked Files 外部链接附件**；鸿蒙 OS 原生兼容性未获官方声明）。 | **【核心采用：学术与研究 PDF 权威库】**<br>通过只读读取或 Better BibTeX / 本地 SQLite 快照将条目与高亮导出为 Obsidian 来源笔记（`type: source`）。**警告**：绝不可将 `zotero.sqlite` 放在双向云盘热写目录下。 |
| **Calibre** | `9.19` (2026-11-21)<br>`GPL-3.0` | **出版级电子书（EPUB, MOBI, AZW3, 图书类 PDF）**。极强的元数据刮削、格式转换、封面管理、虚拟书库以及命令行工具 `calibredb`。 | 强制接管目录结构（`Author/Title (ID)/file.ext`）与根目录下的 `metadata.db` (SQLite)。 | 桌面端全平台；内置 Content Server（Web OPDS/浏览器阅读）；移动端可通过第三方 OPDS 客户端（如 Librera、静读天下）访问。 | **【核心采用：电子书权威库】**<br>利用 `calibredb list --for-machine`（输出 JSON）只读同步书目元数据至 Knowledge OS 资产注册表。**警告**：官方 FAQ 明确警告严禁多客户端并发读写或网盘实时同步正在运行的 Calibre 库目录。 |
| **Kavita** | `v0.9.1.x`<br>`GPL-3.0` | **自托管数字阅读服务器（漫画、轻小说、EPUB、PDF）**。现代化 Web 阅读界面，支持阅读进度同步、OPDS-PS、多用户与智能收藏夹。 | 扫描用户既有目录（**不强制改写原文件夹结构**），自身维护 SQLite 数据库（C# / ASP.NET Core 后端）。 | 响应式 Web UI（手机浏览器直连）+ 支持 OPDS 的移动阅读器。 | **【可选扩展：局域网 Web 阅读层】**<br>由于不破坏原目录结构，可在桌面端作为后台按需启动的局域网阅读器，供手机在家里通过 Wi-Fi 流式阅读大体积 EPUB/漫画/PDF，免去将 GB 级书籍塞入手机。 |
| **Komga** | `v1.30.1`<br>`MIT` | **漫画、杂志、图像集与固定版式 EPUB/PDF 媒体服务器**。完善的 REST API、WebPub 清单支持、极佳的系列/卷册元数据管理。 | 原位读取既有目录（Read-only 友好），Kotlin/Spring Boot 架构 + SQLite。 | Web UI + 丰富的第三方客户端（Mihon/Tachiyomi 扩展、Panels、OPDS）。 | **【按需采用：画册/杂志/多卷漫画】**<br>MIT 许可证非常宽松；若用户有大量技术画册、扫描版杂志或分卷图像资料，Komga 是比 Calibre 更轻量的流式预览服务；普通文字书籍优先用 Calibre / Kavita。 |
| **Paperless-ngx** | `v3.5.1`<br>`GPL-3.0` | **扫描件、个人行政文档、账单、合同、证书 DMS（文档管理系统）**。自动监听消费目录（Consume folder）、Tesseract OCR、生成 PDF/A、基于机器学习的自动标签/对应方匹配。 | Docker 容器化部署（Django + Celery + Redis + PostgreSQL/SQLite），原件与归档 PDF/A 双保存。 | 优秀 Web UI + 多款社区移动 App（支持手机拍照直接上传归档）。 | **【场景化采用 / 架构借鉴】**<br>适合管理「发票、合同、体检报告、证件扫描件」等个人事务档案。但对于「知识型长文档/书籍」，其基于 Docker 的多服务常驻栈在 Windows 单机上偏重；Knowledge OS 可直接借鉴其 `Consume -> OCR -> 归档 -> 元数据入库` 管道，用本地 Python 脚本轻量实现。 |
| **Karakeep** *(原 Hoarder)* / **SingleFile** | `AGPL-3.0` (两者) | **网页剪藏、书签与全页面归档**。SingleFile 将完整网页（含 CSS/图片）打包为单文件 `.html`；Karakeep 提供自托管书签 + AI 自动打标 + 全文检索。 | SingleFile 输出独立 `.html` 文件；Karakeep 使用 SQLite + 本地文件存储。 | 浏览器扩展（桌面）+ 移动端分享菜单（Karakeep 支持 iOS/Android）。 | **【核心采用：SingleFile + Obsidian Web Clipper】**<br>网页易失效（Link Rot）。重要外部文章必须保存兩份或分层保存：① 用 **SingleFile** 存完整不可变 `.html` 原件到库外 `web_archives/`；② 用 **Obsidian Web Clipper** 提取干净 Markdown 摘要进 Vault 来源笔记。 |
| **Audiobookshelf** | `GPL-3.0` | **有声书、播客与音频课程自托管服务**。保留精确播放进度、支持章节元数据与移动端离线缓存。 | Node.js + SQLite，原位挂载音频目录，不破坏文件结构。 | Web UI + 官方 iOS/Android 客户端。 | **【可选扩展：纯音频课程/播客】**<br>若音频课程与有声书体量较大，可在局域网按需启用；但知识提炼仍需经过本报告第 5 节的 `whisper.cpp` 本地转录管线进入 Obsidian。 |
| **Immich** | `AGPL-3.0` | **自托管照片与视频资产管理**。支持本地 CLIP 语义搜图、人脸识别、OCR 与时间线。 | Docker (NestJS + PostgreSQL/Vector + Redis)，原件按模板目录存储。 | 极佳的 Web 与原生移动客户端。 | **【边界隔离：不混入知识库核心】**<br>个人生活相册与家庭视频应与「知识型图表/白板照片/信息图」分开。进入知识体系的白板照片、截图与图表，直接走本地 OCR/VLM 解析并作为受管资产归档。 |

### 1.2 Obsidian 核心功能、社区插件与外部集成调研

依据 [R03-obsidian.md](docs/research/R03-obsidian.md) 与 [PLUGIN_SELECTION.md](docs/PLUGIN_SELECTION.md) 的严格核查，我们对 Obsidian（当前本机可执行文件版本 `1.13.7.0`，官方 npm API 类型包 `1.14.4 / MIT`）的能力边界界定如下：

#### 1.2.1 Obsidian 官方核心功能（V0.1 - V1.0 权威基线）

* **Properties（属性 / Frontmatter）**：支持 `text`、`list`、`number`、`checkbox`、`date`、`datetime` 六类扁平化属性。全库同名属性强制共享同一类型，**UI 不支持嵌套 YAML 对象编辑**。因此，我们的资产引用与元数据必须设计为**单层扁平键**（如 `source_ref`、`asset_id`、`locator`、`input_hash`），复杂的候选置信度、版本快照和关系理由存放在库外或独立 JSON 回执中。
* **Bases（数据库视图）**：官方原生动态视图功能，直接从本地 Markdown 文件与 Properties 读取数据并按语法过滤、排序、分组。可原生构建「待审核队列」「各领域（D01-D12）来源资料表」「特定资产类型（课程/论文/书籍）索引表」，**完全无需在初期依赖 Dataview 执行高风险的 JS 动态查询**。
* **Search & Backlinks（搜索与反向链接）**：原生支持属性过滤（如 `["source_ref": "ast-..."]`）、路径、标签与字面匹配；Backlinks 自动区分「已建立内部链接」与「未链接字面提及（Unlinked Mentions）」。局限在于：原生 Search 不索引库外 PDF/视频，且不提供稳定的外部程序化 BM25 排序 API。
* **Templates & Canvas（核心模板与白板）**：核心 Templates 提供零摩擦的新建笔记属性骨架；Canvas（`.canvas`，遵循开源 JSON Canvas 1.0 规范）适合在研究课题（`type: research`）阶段将多个来源笔记、问题与证据卡片进行空间化编排（注意：Canvas 上的纯文本卡片不会进入 Backlinks，关键节点必须落地为带 UUID 的独立 Markdown 笔记）。
* **Obsidian URI & 官方 CLI**：
  * **URI 协议**：`obsidian://open?vault=<vault>&file=<file>`（或通过插件/脚本按唯一 ID 跳转），是从外部工具（Zotero、PDF 阅读器、本地检索 Web 台）一键跳回 Obsidian 笔记的桥梁。
  * **官方 CLI（Installer 1.12.7+）**：支持在桌面端通过命令行交互、读写与查询 Bases，但依赖正在运行的桌面客户端进程，批处理脚本应优先直接读写文件系统并在事前/事后校验 SHA-256。

#### 1.2.2 社区插件评估与「零插件基线、按需受控准入」策略

> [!WARNING]
> **安全与跨端兼容性红线**：Obsidian 社区插件运行在宿主进程内，非沙箱化（继承桌面完整文件系统与网络权限）。此外，用户手机为 **鸿蒙 OS（HarmonyOS）**，官方移动发行仅提供 iOS 与 Android APK，社区插件清单中的 `isDesktopOnly: false` **绝不能等同于鸿蒙真机可用**。因此，系统架构必须做到**即使关闭全部社区插件（Restricted Mode），所有笔记、资产索引、引用关系依然 100% 可读、可检索、可导航**。

| 插件名称与核实版本 | 仓库与许可证 | 平台声明 | 核心能力与外部集成方式 | 风险评估与工程准入决策 |
|---|---|---|---|---|
| **Zotero Integration**<br>`3.2.1` (2024-08-11) | [mgmeyers/obsidian-zotero-integration](https://github.com/mgmeyers/obsidian-zotero-integration/tree/3.2.1)<br>`GPL-3.0` | **仅桌面** (`isDesktopOnly: true`) | 依赖桌面 Zotero + Better BibTeX，通过模板导入文献元数据、PDF 高亮批注及带页码的 `zotero://open-pdf/...` 深度链接。 | **【P1 受控备选 vs 外部脚本替代】**<br>插件已有一段时间未发新版，且与 Zotero 10.x 的兼容性需实测。**更稳健的推荐方案**：由 Knowledge OS 的桌面 Python 同步脚本（`tools/zotero_sync.py`）直接只读解析 Zotero SQLite（拷贝快照后读取）或 Better BibTeX 导出的 JSON，生成符合本项目 `DATA_STANDARD_V0.1` 的 `source` 笔记，彻底解耦插件版本故障。 |
| **PDF++**<br>`0.40.31` (2025-08-30) | [RyotaUshio/obsidian-pdf-plus](https://github.com/RyotaUshio/obsidian-pdf-plus/tree/0.40.31)<br>`MIT` | 桌面/移动 | 增强内置 PDF 阅读器，支持不修改原 PDF 文件、将高亮坐标与摘录直接以块引用语法写入 Markdown 笔记，支持库外 PDF 链接（桌面端）。 | **【P2 桌面精读可选】**<br>实现了「PDF 原件零修改、批注留在 Markdown」的理想范式。但库外巨型 PDF 在移动端不可用，仅限桌面端精读单篇 PDF 时开启，且摘录文本必须同时落盘为普通 Markdown 引用块，保证卸载插件后仍可读。 |
| **Dataview**<br>`0.5.70` (2025-04-07) | [blacksmithgu/obsidian-dataview](https://github.com/blacksmithgu/obsidian-dataview/tree/0.5.70)<br>`MIT` | 桌面/移动 | DQL 与 DataviewJS 动态表格与统计查询。 | **【V0.1 不启用，原生 Bases 替代】**<br>原生 **Bases** 已覆盖 90% 的属性过滤与领域视图需求；DataviewJS 存在代码执行风险且增加移动端启动开销。 |
| **QuickAdd** `2.33.3` / **Templater** `2.27.0` | [chhoumann/quickadd](https://github.com/chhoumann/quickadd/tree/2.33.3) (`MIT`)<br>[SilentVoid13/Templater](https://github.com/SilentVoid13/Templater/tree/2.27.0) (`AGPL-3.0`) | 桌面/移动 | 快速捕获宏、动态模板变量与系统命令调用。 | **【V0.1 暂缓，优先原生模板】**<br>禁止多端向同一收件箱文件并发追加（极易引发同步冲突）。捕获统一采用「每条独立 `<UUID>.md` + 静态核心模板」。 |
| **Smart Connections**<br>`4.7.2` (2026-08-06) | [brianpetro/obsidian-smart-connections](https://github.com/brianpetro/obsidian-smart-connections/tree/4.7.2)<br>自定义许可 | 桌面/移动 | 库内笔记本地 Embedding 与相似笔记侧边栏。 | **【不采用其内置索引，由本地 AI 检索网关替代】**<br>自定义许可证限制代码复用；且仅能索引 Vault 内 Markdown，无法统一检索库外数 TB 的书籍、PDF 与课程字幕。我们将使用自控的本地 Python + RTX 5070 Ti 检索服务统一索引 Vault 与库外资产。 |
| **Local REST API** / **URI 桥接** | 外部集成模式（非单一插件强制依赖） | 仅桌面 | 将外部服务与 Obsidian 连接。 | **【优先采用文件系统原子写入 + Obsidian URI】**<br>外部后台进程绝不直接改写用户正在编辑的笔记；所有派生数据通过本地审批回执与原子文件操作落盘，Obsidian 自动感知文件变更并刷新视图。 |

---

## 2. 开源项目选型矩阵

针对任务 9 与 R10 的要求，我们围绕**资料管理、文档解析、OCR、音视频转录、全文/向量检索、去重校验与加密备份**七大核心环节，筛选出活跃、许可证清晰、可直接在 Windows 工作站（RTX 5070 Ti + 48GB RAM）落地的开源项目矩阵。每项均明确标注**复用策略（直接采用 / 封装复用 / 参考 / 不采用）**：

| 功能域 | 开源项目名称 | GitHub 仓库 / 官方地址 | 许可证 | 最新核实版本 / 维护状态 | 核心功能与硬件适配（RTX 5070 Ti + 48GB RAM） | 部署难度 | 项目决策与适配建议 |
|---|---|---|---|---|---|---|---|
| **学术文献管理** | **Zotero** | [zotero/zotero](https://github.com/zotero/zotero) | `AGPL-3.0` | `10.0.9` (2026-11 活跃) | 论文、报告、PDF/EPUB 批注管理，浏览器一键抓取，本地 SQLite 存储 | ★☆☆☆☆ (原生安装包) | **【直接采用】** 作为学术论文与重度精读 PDF 的桌面管理端；通过只读快照脚本同步元数据与高亮到 Obsidian。 |
| **电子书库管理** | **Calibre** | [kovidgoyal/calibre](https://github.com/kovidgoyal/calibre) | `GPL-3.0` | `9.19` (2026-11 极活跃) | 电子书元数据管理、格式转换、`calibredb` 命令行 JSON 导出與 OPDS 服务 | ★☆☆☆☆ (原生安装包) | **【直接采用】** 管理 EPUB/MOBI/AZW3 出版图书；禁止网盘实时同步其库目录，由脚本调用 `calibredb list` 只读提取书目。 |
| **局域网阅读服务** | **Kavita** | [Kareadita/Kavita](https://github.com/Kareadita/Kavita) | `GPL-3.0` | `v0.9.1.x` (2026 活跃) | 原位挂载目录的 Web 阅读服务器（EPUB/PDF/漫画），支持手机浏览器与 OPDS | ★★☆☆☆ (单二进制/Docker) | **【按需采用（Phase 2）】** 当需要在手机端流式阅读库外大体积 EPUB/漫画/PDF 时，在桌面端按需启动，不改写原始目录。 |
| **深度 PDF 转 Markdown** | **Docling** | [docling-project/docling](https://github.com/docling-project/docling) | `MIT` | LF AI & Data 基金会托管 (2026 极活跃) | IBM 开源的高精度文档解析器，支持复杂多栏排版、表格重构、公式识别、结构化导出 Markdown 与 JSON（含页面坐标 Bounding Box） | ★★☆☆☆ (`pip install docling`) | **【封装复用（主力深度解析器）】** MIT 许可证无任何商业或规模限制；在 RTX 5070 Ti 上本地 GPU 加速运行，将精读 PDF 转化为带页码与坐标的派生 Markdown 供检索。 |
| **复杂中文 PDF/公式解析** | **MinerU** | [opendatalab/MinerU](https://github.com/opendatalab/MinerU) | `Apache-2.0` (附超大规模商用门槛条款) | 2026 极活跃 | 针对中文学术文献、复杂扫描件、跨页表格、LaTeX 公式的高质量 PDF 转 Markdown/JSON 工具 | ★★★☆☆ (Python + 权重下载) | **【封装复用（中文文献增强备选）】** 个人使用完全免费合规；当 Docling 处理古老中文竖排/劣质扫描件效果不佳时，作为兜底解析引擎。 |
| **快速轻量 PDF 提取** | **pypdf** / **PyMuPDF** | [py-pdf/pypdf](https://github.com/py-pdf/pypdf) | `BSD-3-Clause` (`pypdf`) / `AGPL-3.0` (`PyMuPDF`) | `pypdf 7.2.0` (2026-11-26 活跃) | 纯文本层快速提取、页数统计、PDF 元数据（XMP/Info）读取与加密检测 | ★☆☆☆☆ (`pip install pypdf`) | **【封装复用（P0 粗筛与快速提取）】** `pypdf` 许可证极度宽松（BSD-3），用于资产入库时的页数探测、是否有原生文本层判定与快速逐页提取。 |
| **本地扫描件 OCR** | **Tesseract OCR** | [tesseract-ocr/tesseract](https://github.com/tesseract-ocr/tesseract) | `Apache-2.0` | `5.5.5` (2026-11-26 活跃) | 经典本地 CLI OCR 引擎，支持 `chi_sim`/`chi_tra`/`eng` 多语种识别与双层可搜索 PDF 生成（配合 `ocrmypdf`） | ★★☆☆☆ (Windows 原生安装包) | **【封装复用】** 无外网依赖、内存占用极低；处理纯文字扫描件、单张截图时作为高性价比本地 CLI 引擎。 |
| **音视频本地转录** | **whisper.cpp** / **faster-whisper** | [ggml-org/whisper.cpp](https://github.com/ggml-org/whisper.cpp) / [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper) | `MIT` (两者) | `whisper.cpp v1.9.6` (2026-11-23 活跃) | 基于 C/C++ (GGML) 或 CTranslate2 的本地 Whisper 语音识别，支持 CUDA 加速与毫秒级时间戳（SRT/VTT/JSON）导出 | ★★☆☆☆ (预编译 CUDA 二进制或 pip) | **【封装复用（核心音视频管线）】** 在 RTX 5070 Ti 上运行 `Large-v3-turbo` 模型，可实现远超实时（10x~20x+ 实时速度）的本地视频课程字幕提取，精确到时间戳。 |
| **网页单文件归档** | **SingleFile** + **Obsidian Web Clipper** | [gildas-lormeau/SingleFile](https://github.com/gildas-lormeau/SingleFile) / [obsidianmd/obsidian-clipper](https://github.com/obsidianmd/obsidian-clipper) | `AGPL-3.0` / `MIT` | 2026 活跃 | SingleFile 将完整网页固化为单文件 HTML；Obsidian Web Clipper 提取干净 Markdown 并自动填充 Frontmatter | ★☆☆☆☆ (浏览器扩展) | **【直接采用】** 双轨制保存：原貌 `.html` 进库外冷资产池防死链，提炼版 `.md` 进 Obsidian Vault 作 `source` 笔记。 |
| **全文检索引擎** | **SQLite FTS5** | [sqlite.org](https://sqlite.org/fts5.html) | `Public Domain` | `3.53.1` (本机 Python 3.12 内置) | 零配置嵌入式全文检索，支持 BM25 排序、`unicode61` 与 `trigram` 分词器，单文件事务安全 | ★☆☆☆☆ (Python 标准库 `sqlite3`) | **【直接采用（核心检索底座）】** 经本机 `sandbox/scale_check.py` 实测，10万级条目内存与 FTS5 构建仅需 0.36 秒；配合结巴分词（`jieba`，MIT）预分词解决中文二字词漏召回问题。 |
| **语义向量与重排框架** | **Sentence Transformers** + **LanceDB / sqlite-vec** | [huggingface/sentence-transformers](https://github.com/huggingface/sentence-transformers) / [lancedb/lancedb](https://github.com/lancedb/lancedb) | `Apache-2.0` (两者) | `sentence-transformers v6.3.0` (2026-11-11) | 本地运行 `BAAI/bge-m3`（多语种稠密+稀疏向量，MIT）与 `BAAI/bge-reranker-v2-m3`（交叉编码重排，Apache-2.0）；LanceDB 提供嵌入式无服务器磁盘向量检索 | ★★☆☆☆ (`pip install`) | **【封装复用（Phase 2 混合检索）】** 无需启动笨重的 Docker 向量数据库集群（如 Milvus/Qdrant Server），LanceDB 或 `sqlite-vec` 直接以本地目录/单文件运行，损坏随时可从派生分块重建。 |
| **重复文件检测** | **Czkawka** (`czkawka_cli`) | [qarmin/czkawka](https://github.com/qarmin/czkawka) | `MIT` (Core & CLI) / `GPL-3.0` (GUI) | 2026 活跃 (Rust 编写) | 极速多线程重复文件查找（按大小 $\rightarrow$ 首尾部分哈希 $\rightarrow$ 全量 BLAKE3/SHA-256）、相似图片（pHash）、相似音频检测 | ★☆☆☆☆ (单文件 CLI/GUI) | **【直接采用 / 脚本互补】** 配合工程内 `tools/audit.py` 做入库前去重盘点；只生成合并与隔离建议清单，严禁自动静默删文件。 |
| **音视频与媒体探测** | **FFmpeg / FFprobe** + **ExifTool** | [FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | `LGPL-2.1+` / `GPL` | 2026 活跃 | `ffprobe` 提取音视频时长、编码、内封字幕流、章节标记（Chapters）；提取音频轨供 Whisper 转录 | ★☆☆☆☆ (命令行二进制) | **【封装复用】** 视频课程入库时只调 `ffprobe` 读元数据与内封字幕（毫秒级完成），不读取全量视频流。 |
| **加密版本化备份** | **restic** + **rclone** | [restic/restic](https://github.com/restic/restic) / [rclone/rclone](https://github.com/rclone/rclone) | `BSD-2-Clause` / `MIT` | `restic v0.20.0` (2026-11-19 活跃) | 内容定义分块去重（CDC）、AES-256 端到端加密快照、增量备份与校验恢复（`restic check` / `restore`） | ★☆☆☆☆ (单文件 CLI) | **【直接采用（核心备份基座）】** 将 Vault、SQLite 注册表与核心资产备份到 4TB HDD，并将加密后的 restic 仓库块同步至百度网盘。 |

---

## 3. 多维度方案比较与推荐系统架构

针对任务 10，我们设计并对比了三套**具有实质区别**的可实施架构方案，并结合用户现有的硬件配置（RTX 5070 Ti + 48GB RAM + 4TB/2TB SSD + 4TB HDD + 11TB 百度网盘 + Windows & 鸿蒙手机）给出量化评估与最终选型。

### 3.1 三套候选架构方案深度对比

| 评估维度 | 架构方案 A：重型自托管微服务全栈架构<br>*(Docker Media & DMS Centric)* | 架构方案 B：Obsidian 中心化全插件内聚架构<br>*(Vault-Monolith & Plugin Heavy)* | 架构方案 C（★推荐）：联邦式薄索引 + 库外分层资产池 + 本地 AI 批处理网关<br>*(Federated Thin-Index & Local Batch Pipeline)* |
|---|---|---|---|
| **核心设计哲学** | 将 PC 当作 7×24 小时家庭服务器，通过 Docker Compose 常驻运行 Paperless-ngx、Kavita、Komga、Immich、Karakeep、PostgreSQL、Qdrant、Ollama 等十余个容器，Obsidian 仅作为前端之一。 | 尽可能把所有 PDF、电子书、图片、音频甚至小视频全部塞进 Obsidian Vault，安装 20+ 个社区插件（Omnisearch、Text Generator、Smart Connections、Dataview、Local GPT 等）在 Obsidian 进程内完成一切。 | **知识（Markdown）与资料（二进制原件）严格分离**。Obsidian 保持零/极少插件的纯净高速状态；Zotero/Calibre 各管专业书刊；本地 Python 批处理守护/CLI 按需驱动 RTX 5070 Ti 完成解析、SQLite FTS5 + 向量混合检索与审批写回。 |
| **存储与文件组织** | 各 Docker 容器各自维护一套内部卷（Volumes）和 PostgreSQL/SQLite，原件被复制或分散在不同容器挂载点。 | 单个巨大无比的 Obsidian Vault（数十 GB 至数 TB），`.obsidian/` 缓存与索引文件极度膨胀。 | **三层清晰解耦**：① Vault（`<1GB` 纯文本笔记与来源卡）；② 派生缓存层（SQLite 注册表 + 解析 Markdown/字幕分块 + 向量库，可随时重建）；③ 库外原始资产池（SSD 热池 + HDD 冷池 + 网盘加密归档）。 |
| **硬件资源利用**<br>*(RTX 5070 Ti / 48GB RAM)* | **常驻开销大**：WSL2 / Docker Desktop 在 Windows 下常驻占用 8GB~16GB 内存，后台容器空转耗电，且 WSL2 跨 Windows NTFS 文件系统（`/mnt/...`）I/O 性能损耗严重。 | **单进程瓶颈**：Obsidian 基于 Electron（Chromium），当库内文件超数万或含大量大体积二进制时，启动变慢、内存溢出，且无法直接高效利用 RTX 5070 Ti 的原生 CUDA 算力做重度排版 OCR 与 Whisper 转录。 | **极致贴合现有硬件**：日常空闲时 0 后台内存占用；当触发批处理（入库/OCR/转录/检索索引）时，Windows 原生 Python/C++ 进程 100% 释放 RTX 5070 Ti（16GB 显存）与 48GB 内存的峰值吞吐，处理完即释放。 |
| **移动端（鸿蒙 OS）体验** | 依赖手机在局域网或配置内网穿透（Tailscale/公网 IP）访问各容器 Web UI；电脑关机或外出无网时，手机完全失联。 | **灾难级失败**：数 TB/数十 GB 无法同步到手机；Obsidian Sync 容量爆表（标准版上限 1GB）；大量社区插件在鸿蒙 OS 上崩溃或无法加载。 | **离线高可用 + 优雅降级**：手机端完整同步 `<1GB` 的 Vault（含全部来源笔记、章节摘要、字幕精华与资产卡片）。即使电脑关机、手机断网，也能在 10 秒内查到「哪本书第几页/哪个课程第几分钟讲了什么」；对需要看原件的条目明确显示设备位置状态。 |
| **数据寿命与抗锁定能力** | 容器升级或数据库迁移失败易导致元数据与原件脱节；多套异构数据库备份复杂。 | 高度受制于社区插件作者是否停更；插件一旦弃坑或修改数据格式，全库面临重构风险。 | **20 年以上长寿设计**：权威数据源只有**普通 Markdown 文件 + 人类可读的 JSON/YAML 审批回执 + 原始文件本身**。SQLite 与向量库全部定义为「可删可重建的派生缓存」。 |
| **开发与维护成本** | ★★★★☆（高：需持续运维 Docker、网络穿透、多库备份与容器升级） | ★★☆☆☆（初期低，后期极高：深陷插件冲突、同步卡死与版本兼容泥潭） | ★★☆☆☆（低且可控：复用现成 Zotero/Calibre + 约 1,500 行高内聚标准 Python 工具集，契约测试完备） |

### 3.2 推荐系统总体架构（方案 C 详细拓扑）

我们强烈推荐采用 **方案 C：联邦式薄索引 + 库外分层资产池 + 本地 AI 批处理网关架构**。其核心模块拓扑如下图所示：

```mermaid
flowchart TB
    subgraph Clients["多端交互层 (Interaction Layer)"]
        DesktopOB["Windows 桌面 Obsidian<br/>(核心知识入口 / Bases 审核 / 唯一发布端)"]
        MobileOB["鸿蒙 OS 手机端<br/>(离线灵感捕获 / 来源笔记查阅 / 状态感知)"]
        ProfTools["桌面专业阅读与标注工具<br/>Zotero 10 (论文/PDF) · Calibre 9 (电子书) · MPV/PotPlayer (视频)"]
    end

    subgraph VaultLayer["权威知识层 (Authoritative Vault Layer - NVMe SSD 1, < 1GB)"]
        MDNotes["核心笔记 (idea / question / concept / research)<br/>YAML Properties + 原文 SHA-256 保护"]
        SourceNotes["来源笔记 (type: source)<br/>绑定 asset_id / work_id / 摘要 / 精确引用锚点"]
        Receipts["本地不可变审批回执 & 受控词表<br/>(Approval Receipts & Taxonomy Dictionary)"]
    end

    subgraph EngineLayer["本地资产与 AI 批处理引擎 (Local Asset & AI Pipeline - RTX 5070 Ti + 48GB RAM)"]
        Scanner["1. 只读扫描与注册器 (Asset Registrar)<br/>UUIDv4 分配 · 大小粗筛 · 按需 SHA-256 · 逻辑根映射"]
        Parser["2. 多模态解析管线 (Extraction Pipeline)<br/>Docling/MinerU (PDF) · Tesseract (OCR) · whisper.cpp (音视频) · SingleFile"]
        Indexer["3. 混合检索与知识发现引擎 (Hybrid Retrieval & RAG)<br/>SQLite FTS5 (BM25+分词) + LanceDB/BGE-M3 (向量) + BGE-Reranker"]
        Gatekeeper["4. 提案生成与写回守门人 (Proposal & Write Gatekeeper)<br/>严格 JSON Schema 校验 · 证据锚点核验 · 隐私拦截"]
    end

    subgraph DerivedStore["可重建派生索引层 (Rebuildable Derived Cache - NVMe SSD 1)"]
        AssetDB[("Asset Registry SQLite<br/>(assets / works / locations / chunks)")]
        ParsedCache["派生全文与字幕缓存<br/>(Parsed Markdown / Pages JSON / SRT)"]
        VectorDB[("本地向量索引<br/>(Chunk Embeddings)")]
    end

    subgraph StoragePool["库外分层物理存储池 (External Tiered Asset Pool)"]
        Tier1["Tier 1 热/温资产池 (4TB + 2TB SSD)<br/>Zotero Storage · Calibre Library · 在学课程 · 常用 PDF"]
        Tier2["Tier 2 本地冷存储与备份池 (4TB HDD)<br/>完结视频归档 · 原始数据集 · restic 本地加密快照库"]
        Tier3["Tier 3 异地加密冷云池 (11TB 百度网盘)<br/>restic 加密仓库镜像 · 历史超大冷归档包 (不作实时热写)"]
    end

    MobileOB <-->|"受控单套同步 (Obsidian Sync / 经验证通道)<br/>仅同步 <1GB 纯文本 Vault"| VaultLayer
    DesktopOB <-->|"原生读写 + 单一批准写入口"| VaultLayer
    ProfTools <-->|"管理与精读原件"| Tier1

    StoragePool -->|"只读元数据枚举 & 按需解析"| Scanner
    ProfTools -->|"calibredb JSON / Zotero 只读快照"| Scanner
    Scanner --> AssetDB
    Scanner -->|"触发深度处理任务"| Parser
    Parser --> ParsedCache
    ParsedCache --> Indexer
    VaultLayer -->|"索引已有笔记"| Indexer
    Indexer <--> AssetDB
    Indexer <--> VectorDB
    Indexer -->|"召回带页码/时间戳的证据块"| Gatekeeper
    Gatekeeper -->|"生成待审提案 -> 人工批准"| Receipts
    Receipts -->|"原子更新白名单属性与链接"| SourceNotes
    Receipts -->|"原子更新关联"| MDNotes

    VaultLayer -.->|"每日 restic 增量加密快照"| Tier2
    AssetDB -.->|"每日 SQLite 在线备份 + restic"| Tier2
    Tier2 -.->|"rclone / 客户端上传加密块"| Tier3
```

---

## 4. 存储与数据规范（任务 3、6、7、8）

本节定义可直接供开发团队建表、编写配置文件和校验脚本的工程规范，并完全向下兼容项目已发布的 [DATA_STANDARD_V0.1.md](docs/DATA_STANDARD_V0.1.md)。

### 4.1 物理磁盘与冷热数据三级分层规划（6TB SSD + 4TB HDD + 11TB 百度网盘）

针对现有 4TB SSD、2TB SSD、4TB HDD 和 11TB 百度网盘，我们制定以下**物理分区与冷热数据分级规范（Tiered Storage Specification）**：

| 存储层级 | 推荐物理介质分配 | 逻辑根标识 (`root_id`) | 存放内容范围 | 访问特性与迁移流转策略 |
|---|---|---|---|---|
| **Tier 0：核心知识与索引热层** | **2TB SSD**（工作与系统盘，建议保证 $\ge 500\text{ GB}$ 富余） | `vault_core`<br>`derived_index` | 1. Obsidian 正式库（`Knowledge-OS-Vault/`，严格限制 `< 1 GB`）<br>2. 资产注册表与检索库（`asset_registry.sqlite`、LanceDB 向量库）<br>3. 派生文本缓存（PDF 解析出的按页 JSON/Markdown、视频转录出的 `.srt`/`.json`，体积通常仅为原视频的 $0.05\%$）<br>4. AI 模型本地权重缓存（BGE-M3、Whisper-large-v3-turbo、Docling 权重，约 $15\sim 25\text{ GB}$） | **最高 IOPS 优先级**。即使某部 50GB 的视频课程已经移入冷盘（HDD）甚至退回百度网盘，其 **几百 KB 的转录字幕与章节索引仍永远保留在 Tier 0 SSD**，确保全文检索与 AI 问答毫秒级响应！ |
| **Tier 1：活跃原始资产温层** | **4TB SSD**（主力数字图书馆盘） | `zotero_main`<br>`calibre_main`<br>`courses_hot`<br>`docs_active`<br>`web_archives`<br>`datasets_hot` | 1. Zotero 完整文献库（论文 PDF、研究报告）<br>2. Calibre 完整电子书库（EPUB/MOBI/PDF 图书）<br>3. 正在学习或近 6 个月内高频查阅的视频课程（`courses_hot`）<br>4. 单文件网页归档（SingleFile `.html`）、活跃研究数据集、重要图表原件 | **桌面端即点即开**。4TB SSD 足以容纳数万册电子书/论文 + 约 2.5TB 高清在学视频课程。 |
| **Tier 2：本地归档与快照冷层** | **4TB HDD**（机械硬盘） | `courses_cold`<br>`datasets_cold`<br>` archives_raw`<br>`backup_restic_local` | 1. **已完成学习/低频访问的大型视频课程与历史原始素材**（约分配 $2.5\text{ TB}$）<br>2. **`restic` 本地加密版本化备份仓库**（约分配 $1.5\text{ TB}$，每日自动对 Tier 0 的 Vault、SQLite 注册表及 Tier 1 的 Zotero/Calibre 核心书库做去重快照） | **顺序读写为主**。当课程在 Tier 1 超过 180 天未打开且学习状态标记为 `completed` 时，通过资产迁移脚本 `tools/asset_migrate.py` 一键移动至 `courses_cold`，仅更新 SQLite 中的 `root_id`，**`asset_id` 与 Obsidian 中的笔记链接 0 改动**。 |
| **Tier 3：远端异地灾备与极冷层** | **11TB 百度网盘** | `baidupan_encrypted_backup`<br>`baidupan_cold_vault` | 1. **`restic` 加密备份仓库的异地镜像**（防本地火灾、盗窃或整机勒索病毒）<br>2. 极低频访问的超大型历史压缩包/全集（必须在本地先登记 `asset_id`、目录清单与 SHA-256，且**私人敏感文件必须经本地 `restic` / `7z AES-256` 加密后再上传**） | **严禁挂载为实时工作盘**；不假定百度网盘提供开放 API。仅在桌面端做定期（如每周/每月）增量上传，或在需要召回某门极冷课程时按资产记录中的网盘相对路径手工下载回 Tier 1/Tier 2。 |

### 4.2 稳定的资料编号、位置映射与来源追溯机制（任务 7）

为了彻底解决「文件改名、跨盘迁移、跨操作系统（Windows vs 鸿蒙）、同一本书有多个格式版本」导致的断链问题，我们设计**三层身份标识模型（Work - Asset - Location）**：

```mermaid
erDiagram
    WORK ||--o{ ASSET : "has_edition_or_format"
    ASSET ||--o{ ASSET_LOCATION : "stored_at"
    ASSET ||--o{ ASSET_CHUNK : "parsed_into"
    ASSET ||--o{ OBSIDIAN_SOURCE_NOTE : "documented_by"
    OBSIDIAN_SOURCE_NOTE ||--o{ OBSIDIAN_CONCEPT_NOTE : "cited_by_with_anchor"

    WORK {
        string work_id PK "UUIDv4 (作品级标识，聚合同一书/课的不同格式)"
        string canonical_title "标准题名"
        string creators_json "作者/讲师列表"
        string work_type "book | paper | course | webpage | audio | image | chat | dataset"
        string external_ids_json "ISBN / DOI / arXiv / URL"
    }

    ASSET {
        string asset_id PK "UUIDv4 (具体文件版本级唯一ID)"
        string work_id FK "关联作品ID (可空)"
        string sha256 "64位小写十六进制全文哈希 (大文件按需计算)"
        string fast_fingerprint "size + head_64k_sha256 + tail_64k_sha256"
        int byte_size "精确字节数"
        string mime_type "application/pdf | video/mp4 等"
        string ext "规范化小写扩展名"
        string edition_note "版次/分辨率/格式说明 (如 '第3版 OCR扫描版')"
        string privacy "private | public | synthetic"
        string ingest_status "registered | parsed | indexed | archived | missing"
        string created_at "UTC ISO8601"
    }

    ASSET_LOCATION {
        int location_id PK
        string asset_id FK
        string device_id "desktop_win_main | mobile_harmony | cloud_baidupan"
        string root_id "逻辑根名 (如 calibre_main / courses_hot)"
        string rel_path "POSIX风格相对路径 (禁止盘符与..)"
        string availability "online_verified | mounted | unmounted | remote_only | missing"
        string last_verified_at "UTC ISO8601"
    }

    ASSET_CHUNK {
        string chunk_id PK "asset_id + '#' + seq"
        string asset_id FK
        string locator_type "page | timestamp | heading | message_id | row_range"
        string locator_value "如 'p.42' 或 '00:17:08-00:18:30'"
        string text_sha256 "分块文本哈希"
        string content_text "提取出的可检索文本"
        string extractor_version "如 'docling-2.x' 或 'whisper-cpp-1.9.6'"
    }
```

#### 4.2.1 逻辑根与跨设备位置映射（`roots.local.json`）

每个设备在本地（**不纳入跨端同步**）维护一份 `config/roots.local.json`。任何笔记或数据库中只记录 `root_id`（如 `courses_hot`）与 POSIX 相对路径（如 ` CS229-ML/Lecture02.mp4`）：

```json
{
  "device_id": "desktop_win_main",
  "roots": {
    "vault_core": { "path": "D:/Knowledge-OS/Vault", "tier": "tier0_ssd", "writable": true },
    "zotero_main": { "path": "F:/Library/ZoteroStorage", "tier": "tier1_ssd", "writable": false },
    "calibre_main": { "path": "F:/Library/CalibreBooks", "tier": "tier1_ssd", "writable": false },
    "courses_hot": { "path": "F:/Library/Courses-Active", "tier": "tier1_ssd", "writable": false },
    "web_archives": { "path": "F:/Library/Web-SingleFile", "tier": "tier1_ssd", "writable": false },
    "courses_cold": { "path": "G:/Archive/Courses-Cold", "tier": "tier2_hdd", "writable": false },
    "baidupan_cold": { "path": "baidupan://KnowledgeOS-ColdArchive", "tier": "tier3_cloud", "mounted": false }
  }
}
```

* **路径解析安全契约**：解析器在拼接 `root.path + rel_path` 时，必须使用 `Path.resolve()` 并断言最终路径严格位于 `root.path` 子树内，**拒绝任何绝对路径、`..` 越界及未经授权的符号链接/重解析点（Reparse Points）**（与 `tools/audit.py` 的安全边界完全一致）。
* **移动端状态感知**：在鸿蒙手机上，由于 `courses_hot` 等大文件根目录未挂载，来源笔记中的静态属性（`availability_summary: "仅桌面 SSD (courses_hot) 存有 1.8GB 原片；本笔记已内嵌完整章节时间戳与核心摘录"`）让用户在手机上**无需依赖任何外部服务即可明确知道原件在哪、当前能否直接打开，并直接阅读已提取的 Markdown 摘要与字幕**。

#### 4.2.2 统一引用与精确锚点协议（Citation & Evidence Anchor Schema）

为了满足约束「**AI 生成内容必须能追溯原始资料**」，我们定义统一的内部引用语法与定位符（Locator）规范：

| 资料模态 | `locator_type` | 标准 `locator` 格式示例 | Obsidian 来源笔记中的可读引用与跳转形式 |
|---|---|---|---|
| **PDF / 电子书（固定页）** | `page` / `page_bbox` | `p.42` 或 `p.42#bbox=72,140,510,280` | `[[<source_note_uuid>\|《深入理解计算机系统》 (p.42)]]` + 桌面辅助 URI `zotero://open-pdf/library/items/<KEY>?page=42` |
| **流式电子书（EPUB）** | `chapter_cfi` | `ch.04#sec-2` 或 `epubcfi(/6/14!/4/2/10)` | `[[<source_note_uuid>\|《设计数据密集型应用》 (第4章 §2)]]` |
| **视频课程 / 音频** | `timestamp` | `ep.02@00:17:08-00:18:45` | `[[<source_note_uuid>\|《交通流模拟课程》 (第2讲 00:17:08)]]` |
| **网页归档（SingleFile）** | `dom_selector` / `heading` | `h2#architecture-overview` | `[[<source_note_uuid>\|网页快照：2026-11-27 归档 (§Architecture)]]` |
| **AI 对话导出记录** | `turn_id` | `conv:8f3a...#msg:12` | `[[<source_note_uuid>\|AI 研讨记录 (Turn #12, 模型: DeepSeek-V4)]]` |
| **结构化数据集（CSV/Parquet）** | `table_slice` | `sheet:main#rows:100-250,col:revenue` | `[[<source_note_uuid>\|城市用水数据集 v1 (rows 100-250)]]` |

### 4.3 八大模态资料的统一管理方法（任务 3）

针对用户现有的八类异构数字资产，我们制定标准化的存储归属、元数据提取与 Obsidian 衔接规范：

| 资产模态 | 物理存放位置（库外） | 权威管理工具 | 纳管与知识转化方法（如何进入 Obsidian） |
|---|---|---|---|
| **1. 电子书**<br>*(EPUB, MOBI, AZW3)* | `calibre_main` (Tier 1 SSD) | **Calibre** | 由 Calibre 统一管理封面、作者、ISBN 与格式转换。通过 `calibredb list --fields id,title,authors,uuid,formats,identifiers --for-machine` 导出 JSON 注册进 `asset_registry.sqlite`。当用户阅读某书时，一键生成该书的 `type: source` 来源笔记，`source_ref` 绑定 `asset:<asset_id>` 及 `calibre:<uuid>`。 |
| **2. 学术论文与长文档**<br>*(PDF, DJVU, DOCX)* | `zotero_main` 或 `docs_active` (Tier 1 SSD) | **Zotero 10** + **Docling / pypdf** | 论文与报告统一放入 Zotero；批注在 Zotero 内完成。入库脚本提取 PDF 页数、DOI、原生文本层；对无文本层的扫描 PDF 自动标记 `needs_ocr: true`，由本地 RTX 5070 Ti 运行 **Docling / MinerU** 转化为带页码分块的派生 Markdown 存入 `derived_index/parsed/`，提取的高亮与人工总结写入 Obsidian `source` 笔记。 |
| **3. 网页与在线长文**<br>*(HTML, Web Articles)* | `web_archives` (Tier 1 SSD，存 `.html` 原件) | **SingleFile** + **Obsidian Web Clipper** | **双轨防失联**：① 浏览器一键用 SingleFile 保存完整自包含 `.html` 至 `web_archives/YYYY/MM/<sha256_prefix>_<slug>.html` 并登记为 `asset_id`；② 同时用 Obsidian Web Clipper 将正文转为 Markdown 存入 Vault 的 `source` 笔记，其 `source_ref` 指向本地 SingleFile `asset_id` 和原始 URL，彻底杜绝网页 404 导致证据灭失。 |
| **4. 视频课程**<br>*(MP4, MKV, MOV)* | 在学：`courses_hot` (Tier 1 SSD)<br>完结：`courses_cold` (Tier 2 HDD) | 本地规范目录树 + **FFprobe** + **whisper.cpp** | 每门课程一个规范目录，内含 `course_manifest.json`（记录课程级 `work_id` 与各集 `asset_id`）。入库时 `ffprobe` 提取时长与章节；若无现成字幕，调用本地 `whisper.cpp` (CUDA) 生成带时间戳的 `.srt` 与段落级 JSON 存入 Tier 0 `derived_index/`。Obsidian 中为整门课（或核心章节）建立 `source` 笔记，按 `00:17:08` 时间戳索引关键知识点。 |
| **5. 音频与播客**<br>*(MP3, M4A, FLAC, WAV)* | `audio_pool` (Tier 1 SSD / Tier 2 HDD) | 本地目录 / **Audiobookshelf** + **whisper.cpp** | 与视频课程共享同一套 `ffprobe + whisper.cpp` 转录管线。转录文本带说话人/时间区间锚点存入派生缓存，供全文与语义检索；人工提炼的观点进入 Obsidian。 |
| **6. 图片、图表与白板拍摄**<br>*(PNG, JPG, WEBP, SVG)* | 大批量素材：`media_pool` (Tier 1 SSD)<br>核心内联图：Vault `attachments/` (严控体积) | 本地 **OCR / VLM (视觉大模型)** + **ExifTool** | 区分两类图片：① 笔记中必须直接显示的精选思维导图/架构图（压缩为 WebP 后可放入 Vault，单张 `< 500KB`）；② 大批量参考截图、书籍拍页、高分扫描图，留在库外 `media_pool`，通过本地 OCR 提取图中文字存入 `ASSET_CHUNK`，在 `source` 笔记中以文字摘要 + `asset_id` 引用。 |
| **7. AI 对话记录**<br>*(ChatGPT / Gemini / API JSON & MD)* | 原始导出包：`chat_archives` (Tier 1 SSD) | 本地清洗转换器 (`tools/chat_ingest.py`) | 呼应 [R10-reuse.md](docs/research/R10-reuse.md) 的审慎结论：**严禁将几千条 AI 聊天记录全量自动倾倒进 Obsidian Vault**（会严重污染知识库信噪比，把 AI 幻觉混同于个人掌握的知识）。原始导出 JSON 作为只读资产存入 `chat_archives/` 并建 FTS5 索引可查；仅当某次对话产出高价值洞见时，提取特定 Turn 生成 `source_kind: mixed`、`verification: unverified` 的草稿笔记，强制要求人工核实并标记模型 ID 与对话节点 ID。 |
| **8. 数据集与代码包**<br>*(CSV, Parquet, SQLite, JSONL, ZIP)* | 活跃：`datasets_hot` (SSD)<br>归档：`datasets_cold` (HDD) | **DuckDB / Python** 元数据探针 | **数据文件绝不进 Vault**。入库脚本使用 Python / DuckDB 自动提取数据集的 Schema（列名、数据类型、行数、缺失率、前 5 行脱敏样本、文件 SHA-256），自动生成一份轻量级 **Data Card（数据卡，即 `type: source` 笔记）** 放入 Obsidian，使研究笔记（`type: research`）可以直接引用该数据集的 Schema 与版本哈希。 |

---

## 5. 资料处理工作流（任务 4）

本节定义从「原始文件发现」到「元数据提取、去重、OCR/转录、分类建议与入库」的全自动化与半自动化流水线。所有步骤遵循**幂等性（Idempotent）**与**原文零破坏（Read-Only on Originals）**原则。

### 5.1 端到端资料处理流水线架构图

```mermaid
flowchart LR
    subgraph Step1["Stage 1: 发现与指纹校验"]
        In["受管目录 / 消费收件箱<br/>(Authorized Roots)"] --> Scan["lstat 扫描 & 安全过滤<br/>(跳过重解析点/云占位符)"]
        Scan --> FastHash["三级漏斗去重与校验<br/>1. byte_size 粗筛<br/>2. 首尾 64KB + 尺寸指纹<br/>3. 候选全量 SHA-256"]
    end

    subgraph Step2["Stage 2: 格式识别与元数据提取"]
        FastHash --> Mime["Magic Bytes 真实格式识别<br/>(防扩展名伪造/损坏检测)"]
        Mime --> Meta["专用探针提取元数据<br/>PDF: pypdf/XMP | 书: calibredb<br/>音视频: ffprobe | 表: DuckDB"]
    end

    subgraph Step3["Stage 3: 本地 GPU 深度解析 (按需队列)"]
        Meta -->|"原生文本/字幕"| Chunk["结构化分块器 (Chunker)<br/>绑定 page / timestamp 锚点"]
        Meta -->|"无文本层扫描 PDF / 图片"| OCR["RTX 5070 Ti 本地视觉管线<br/>Docling / MinerU / Tesseract"]
        Meta -->|"无字幕音视频课程"| ASR["RTX 5070 Ti 本地语音管线<br/>FFmpeg 抽音频 -> whisper.cpp"]
        OCR --> Chunk
        ASR --> Chunk
    end

    subgraph Step4["Stage 4: 索引构建与分类提案"]
        Chunk --> Store[("写入派生存储<br/>SQLite FTS5 + LanceDB 向量")]
        Store --> Classify["受控词表分类与关联提议<br/>(D01-D12 领域 + 候选链接白名单)"]
        Classify --> Review["人工审核队列 (Obsidian Bases)<br/>确认后生成不可变回执并写回"]
    end
```

### 5.2 核心处理环节技术细则

#### 5.2.1 自动文件识别与完整性校验（File Identification & Integrity）

1. **真实类型识别（Magic Bytes Inspection）**：不盲信文件扩展名（例如有些损坏的下载文件名为 `.pdf` 实际是报错的 `.html` 网页，或 `.mp4` 头损坏）。入库探针读取文件头部前 4KB 字节比对 Magic Signatures（如 `%PDF-`、`PK\x03\x04` 等），并对容器格式调用只读校验（`pypdf` 解析 Root 对象、`ffprobe` 检查音视频流完整性、`zipfile.testzip()` 检查压缩包 CRC）。损坏文件标记 `ingest_status = "corrupted"` 并单独输出异常清单。
2. **云占位符与重解析点安全拦截**：沿用并扩展 `tools/audit.py` 的安全机制，检查 Windows 文件属性 `FILE_ATTRIBUTE_REPARSE_POINT`、`FILE_ATTRIBUTE_OFFLINE`、`FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS`。遇到未下载到本地的网盘占位符，仅记录离线状态，**绝不触发隐式全量自动下载**。

#### 5.2.2 三级漏斗重复检测算法（3-Stage Deduplication Funnel）

针对数 TB 资料（尤其是几百 GB 的 4K 视频课程与大型 PDF），若无差别计算全量 SHA-256 会导致数小时的无谓磁盘读取。我们设计**三级漏斗去重法**：

* **Level 1（零 I/O 元数据粗筛）**：基于 `lstat().st_size` 分组。如 [ASSET_AUDIT.md](docs/ASSET_AUDIT.md) 实测所示，2,838 个文件中仅有 975 个文件落在 270 个同大小组内，直接过滤掉 **65.6%** 不可能字节级重复的文件。
* **Level 2（微秒级首尾快速指纹 `fast_fingerprint`）**：对同大小候选组（或大小 $> 100\text{ MB}$ 的巨型视频），仅读取 `头部 64KB + 中部 64KB + 尾部 64KB` 连同 `byte_size` 计算 SHA-256。此步骤在 NVMe SSD 上每秒可筛查上千个大文件，排除 99% 同大小不同内容的文件。
* **Level 3（精确全量 SHA-256 与近似内容去重）**：
  * **精确字节重复**：对通过 Level 2 的候选对计算全文件 SHA-256。若哈希完全一致，在 `ASSET_LOCATION` 表中登记为**同一 `asset_id` 的多处副本（Multi-Replica）**，并生成《重复文件清理建议报告》。**严禁程序自动静默删除任何副本**，必须由人工确认保留哪个逻辑根下的副本。
  * **跨格式/跨版次作品聚合（Fuzzy Work Deduplication）**：当同一本书既有 `EPUB` 又有 `PDF`，或视频经过转码字节不同，系统通过提取出的规范化 `DOI / ISBN` 或 `规范化标题 + 作者 + 文本 MinHash / SimHash 相似度 (> 0.85)`，将它们关联到同一个 `work_id` 下，避免在 Obsidian 中针对同一本书重复创建多个孤立的来源笔记。

#### 5.2.3 本地 OCR 与复杂 PDF 版面解析管线（RTX 5070 Ti 加速）

* **路由策略（Router）**：
  1. 先由 `pypdf` 逐页抽检文本密度（字符数/页）与乱码率（私有编码区 PUA 字符占比）。
  2. **原生数字 PDF（文本层完好且无复杂多栏表格）**：直接快速提取文本，按页与章节标题切块（耗时 `< 0.5 秒 / 百页`）。
  3. **扫描版 PDF、双栏学术论文、含大量表格与数学公式的教材**：推入本地 GPU 解析队列，调用 **Docling**（MIT）或 **MinerU**。利用 RTX 5070 Ti 的 16GB 显存，并行运行版面分析（Layout Analysis）、表格结构识别（TableFormer）与公式转 LaTeX（Formula Recognition）。
  4. **单张白板照片/零散截图**：调用本地 **Tesseract 5.5.5** 或本地多模态视觉模型提取文字。
* **输出规范**：解析结果**不覆盖原 PDF**，而是以 `<asset_id>.parsed.json` 和 `<asset_id>.parsed.md` 存入 `derived_index/parsed/`。JSON 中精确保留每一段话所属的 `page_no`、章节层级 `heading_path` 及页面坐标 `bbox`，确保后续检索命中时能 100% 定位到原书第几页。

#### 5.2.4 本地音视频课程自动转录与章节对齐管线

1. **优先复用内封/外挂字幕**：入库脚本首先扫描同级目录是否存在同名 `.srt` / `.vtt` / `.ass`，并用 `ffprobe` 检查视频容器内是否内封字幕流（`codec_type == "subtitle"`）。若有，直接提取并标记 `extractor_version = "native_subtitle"`。
2. **本地 GPU 极速语音转录（`whisper.cpp` / `faster-whisper`）**：
   * 对无字幕的在学课程，调用 `ffmpeg -i input.mp4 -vn -ar 16000 -ac 1 -c:a pcm_s16le temp.wav` 抽取 16kHz 单声道音频流（不加载视频画面，内存占用极低）。
   * 调用基于 CUDA 的 **whisper.cpp (`v1.9.6`)** 或 **faster-whisper**，加载 `large-v3-turbo` 模型（显存占用仅约 `3.5GB ~ 4.5GB`，在 RTX 5070 Ti 16GB 显存上绰绰有余）。
   * **语义按章聚合分块（Timestamp-Aligned Semantic Chunking）**：Whisper 原生按单句输出的字幕非常碎片化（每句仅几秒）。后处理脚本按**静音间隔 + 语义连贯窗口（每块约 60~180 秒，或 300~600 字）**合并为知识段落块（`ASSET_CHUNK`），记录精确起止时间戳（如 `00:17:08-00:19:12`），使检索返回的是一段完整可理解的讲授内容，而非破碎的半句话。

#### 5.2.5 受控资料分类与人工批准入库（Taxonomy & Approval）

严格遵循 [ARCHITECTURE_V0.1.md](docs/ARCHITECTURE_V0.1.md) 与 [R01-taxonomy.md](docs/research/R01-taxonomy.md) 的分类契约：
* **一级领域入口固定为 D01–D12**（如 `D02 信息与计算技术`、`D07 经济、金融与商业`），支持多归属（例如《量化金融中的机器学习》同时归入 `["D02", "D07"]`）。
* **二级主题受控词表（Controlled Topics Dictionary）**：所有自动分类器（无论是基于本地标题/目录关键词规则，还是调用本地/授权模型）只能从已批准的主题词表中选择 `topics`；若发现新概念，只能写入 `topic_suggestions` 供人工在审批界面确认，**严禁 AI 自动在库内制造数千个未受控的碎片标签或空目录**。

---

## 6. Obsidian 集成方式与知识笔记分离架构（任务 2、6、7）

### 6.1 原始文件与 Markdown 笔记分离的「影子来源卡（Shadow Source Card）」模式

在 Knowledge OS 中，并不是每一份躺在硬盘里的文件都需要在 Obsidian 里生成一篇 `.md` 文件（否则 10 万个文件会直接拖垮 Obsidian 的文件索引）。我们采用**「全量进 SQLite 资产表，精读/引用进 Obsidian 来源笔记」**的双层分离架构：

| 层级 | 存储载体 | 覆盖范围 | 数据性质与作用 |
|---|---|---|---|
| **全量资产注册层**<br>*(Asset Registry)* | `derived_index/asset_registry.sqlite` + `parsed_chunks` | **100% 经过授权扫描的库外资产**（数万至数十万册书、论文、视频集、网页快照） | **机器可重建索引**。不占用 Obsidian Vault 空间，不影响手机同步速度。提供全局检索（FTS5 + 向量）底座。 |
| **活跃来源笔记层**<br>*(Obsidian Source Notes)* | Obsidian Vault 内 `sources/<asset_uuid>.md` (`type: source`) | **仅限用户正在阅读、已经摘录、或被任意思考/研究笔记引用过的资产**（通常数百至数千篇） | **权威知识实体**。保存该资料的标准元数据引用、用户自己的核心总结、经过核实的原文摘录块，以及跨端可见的可用性提示。 |
| **内化知识与研究层**<br>*(Second Brain & Institute)* | Obsidian Vault 内 `notes/<uuid>.md` (`type: idea / question / concept / research`) | 用户个人的灵感、概念解释、研究假设与正反证据 | **核心个人智慧资产**。通过 `source_ref` 或带锚点的双链 `[[<source_note_uuid>#p42]]` 指向来源笔记，严格区分「原书说了什么」与「我是怎么理解和应用的」。 |

### 6.2 标准来源笔记（`type: source`）YAML 与正文规范示例

以下是一份完全符合 [DATA_STANDARD_V0.1.md](docs/DATA_STANDARD_V0.1.md) 扁平属性契约、且能通过 `sandbox/verify_research.py` 校验扩展的 Obsidian 来源笔记范本：

```markdown
---
id: "b9af7fc4-126c-4a54-872f-b503979f328c"
schema_version: 1
created: "2026-11-27T11:30:00Z"
type: source
domains: ["D02", "D04"]
topics: []
source_kind: external
source_ref: "asset:7c9e6679-7425-40de-944b-e07fc1f90ae7"
statement_kind: factual_claim
verification: supported
understanding: can_explain
ai_status: approved
privacy: private
aliases: ["模拟课程·交通流 第2讲", "微观跟驰模型讲座"]
review_ref: "f47ac10b-58cc-4372-a567-0e02b2c3d479"
related: ["[[38c1031e-8e56-435f-a316-80a835a1e701]]"]
---
# 模拟课程·交通流（第 2 讲：微观跟驰模型与不稳定性）

## 资产定位与跨端状态（由资产同步器生成于回执区，不手工硬编码盘符）

- **资产 ID (`asset_id`)**：`7c9e6679-7425-40de-944b-e07fc1f90ae7`
- **作品 ID (`work_id`)**：`11a2b3c4-d5e6-4f7a-8b9c-0d1e2f3a4b5c`
- **物理指纹 (`sha256`)**：`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
- **逻辑位置**：`{courses_hot}/traffic-flow-sim/part-02.mp4` (245.8 MB, 时长 00:48:12)
- **多端可用性**：桌面端 `可本地打开 (Tier 1 SSD)` · 移动端 `无本地视频副本（仅查阅下方时间戳摘录与笔记）`

## 个人核心理解（Human Authored）

本讲核心解释了为什么在没有瓶颈路段的环形道路上，仅凭驾驶员反应延迟（$\tau$）与过度刹车就会自发产生“幽灵堵车”（Stop-and-go waves）。当反应延迟乘以敏感系数超过临界阈值时，车队从局部稳定退化为弦不稳定（String Instability）。

## 原文证据与精确锚点摘录（Evidence Anchors）

> [!quote] 锚点 `ep.02@00:17:08-00:18:22` · 来源：本地 Whisper 转录（经人工核对）
> “如果前车速度发生微小扰动 $\Delta v$，后车在延迟 $\tau$ 秒后才做出减速度响应，当车队长度超过 15 辆车时，扰动幅值被指数级放大……”
```

### 6.3 原生 Bases 视图与桌面/移动端协同交互

1. **利用 Obsidian 原生 Bases 构建数字图书馆控制台**：
   * **《在学资料与文献台》(`Library-Active.base`)**：过滤 `type == "source"`，按 `domains`、`source_ref` 和 `understanding` 分组展示。
   * **《待审核分类与关联台》(`Review-Queue.base`)**：过滤 `ai_status == "review"` 或 `ai_status == "pending"`，如 [R03-obsidian.md](docs/research/R03-obsidian.md) 所述，**审核视图不暴露原文编辑列**，防止在表格点击时意外篡改笔记正文导致 `input_hash` 失效。
2. **桌面端一键跳转原件（Zero-Friction Deep Linking）**：
   * 对于 Zotero 管理的 PDF：来源笔记正文中附带标准 `zotero://open-pdf/library/items/<ITEM_KEY>?page=42` 链接，在桌面 Obsidian 中点击直接唤醒 Zotero 并精确翻到第 42 页。
   * 对于库外视频课程/电子书：通过本地注册的轻量级自定义 URI 处理器（`kos://open?asset=<asset_id>&loc=00:17:08`）或桌面快捷命令，查询本地 `asset_registry.sqlite` + `roots.local.json`，自动调用系统默认播放器（如 MPV / PotPlayer `--start=00:17:08`）直接跳转到该秒数播放！

---

## 7. AI 检索架构与跨文档知识发现（任务 5）

### 7.1 为什么单一检索方式在中文个人知识库中必然失败？

在 [R10-reuse.md](docs/research/R10-reuse.md) 与 [R05-ai-engine.md](docs/research/R05-ai-engine.md) 的本机实测中，我们已经获得了两条关键的**实证反例**：
1. **SQLite FTS5 原生分词的中文短词漏召回**：在 SQLite 3.53.1 实测中，对文本 `"储能电池材料"`，使用默认的 `unicode61` 分词器检索 `"电池"` 或 `"电池材"` 返回行数为 **0**；使用 `trigram`（三元组）分词器检索三字词 `"电池材"` 命中 **1**，但检索二字核心词 `"电池"` 依然返回 **0**！
2. **纯字面匹配与纯向量检索的各自盲区**：在 `sandbox/verify_research.py` 的 26 条捕获测试中，第 23 条用户输入日常表达 `"为什么盈利的店仍可能没有现金发工资？"`，纯字面检索因为没有出现 `"现金流"` 二字而漏召回；第 24 条提到名为 `"《冷链》"` 的画作，字面检索却错误关联到物流运输领域的 `"冷链"` 概念。

因此，大规模个人数字图书馆**必须采用「中文增强全文检索 + 本地稠密向量检索 + 交叉编码器重排 + 确定性元数据过滤」的混合检索（Hybrid Search）架构**。

### 7.2 本地优先混合检索与 RAG 架构设计（基于 RTX 5070 Ti + 48GB RAM）

```mermaid
flowchart TB
    Query["用户查询 / 新捕获灵感原文<br/>(Query / Raw Capture)"] --> Pre["查询预处理与消歧<br/>提取受控词表别名 · 识别领域/格式过滤条件"]

    Pre --> Ch1["通道 1：精确与别名确定性召回<br/>(标题 / Aliases / 受控主题 ID / 双字词显式表)"]
    Pre --> Ch2["通道 2：SQLite FTS5 全文检索<br/>(jieba 中文预分词 + unicode61 + Trigram 互补, BM25)"]
    Pre --> Ch3["通道 3：本地语义向量检索<br/>(LanceDB / sqlite-vec + BAAI/bge-m3 1024维向量)"]

    Ch1 -->|"Top-20"| RRF["倒数排序融合与去重<br/>(Reciprocal Rank Fusion, RRF, k=60)<br/>按 chunk_id / asset_id 聚合"]
    Ch2 -->|"Top-50"| RRF
    Ch3 -->|"Top-50"| RRF

    RRF -->|"合并候选 Top-30 Chunks"| Rerank["本地 GPU 交叉编码重排 (Cross-Encoder Reranker)<br/>模型：BAAI/bge-reranker-v2-m3 (RTX 5070 Ti 推理 < 50ms)"]

    Rerank -->|"校准得分 Threshold 过滤<br/>低于阈值直接弃权 (Abstain)"| TopK["Top-5 高置信证据块<br/>(携带 asset_id + revision + page/timestamp + 原文摘录)"]

    TopK --> ModeA["模式 A：带严格溯源的 RAG 问答<br/>逐句强制绑定 [asset_id#locator]"]
    TopK --> ModeB["模式 B：跨文档知识发现与链接提议<br/>输出严格 JSON (related / extends / contrasts_with / example_of)"]
```

#### 7.2.1 三通道召回与中文分词补强方案

1. **通道 1：标题、别名与受控词表精确匹配（Exact & Alias Channel）**
   * 直接扫描笔记与资产的 `title`、`aliases`、`topics` 及外部标识符（DOI/ISBN/精确文件名）。如 `sandbox/scale_check.py` 实测，10 万级条目的内存确定性子串与别名匹配仅需 **0.011 秒**，彻底解决二字核心专有名词（如“电池”、“熵增”）的精确召回。
2. **通道 2：SQLite FTS5 双索引中文全文检索（Lexical BM25 Channel）**
   * 为了在不引入重型 Elasticsearch 的前提下根治 FTS5 二字中文词漏召回，在写入 `chunks_fts` 虚拟表前，使用 Python `jieba`（MIT 许可，挂载自定义受控主题词典）对中文文本进行预分词并以空格连接，存入 `unicode61` 列，同时辅以 `trigram` 虚拟表支持任意 $\ge 3$ 字符的模糊子串与代码片段搜索。
3. **通道 3：本地多语种稠密向量检索（Dense Semantic Channel）**
   * **嵌入模型选型**：选用开源 **BAAI/bge-m3**（MIT 许可证，支持中英跨语言、最大 8192 Token 上下文，1024 维向量）。在 RTX 5070 Ti 上，FP16 推理显存占用仅约 `2.2 GB`，每秒可编码数百个文本块。
   * **向量存储选型**：采用 **LanceDB**（Apache-2.0，基于磁盘列式存储 `.lance` 文件，零独立服务端进程）或 **sqlite-vec**（MIT，直接作为 SQLite 扩展加载）。以 100 万个知识分块（相当于约 2,000 本书或数千小时课程字幕）计算，1024 维 FP16 向量仅占用约 `2 GB` 磁盘空间与内存缓存，48GB 内存可轻松全量常驻！

#### 7.2.2 倒数排序融合（RRF）与 Cross-Encoder 语义重排

三路召回的结果按分块 ID（`chunk_id`）通过 **RRF（Reciprocal Rank Fusion）** 公式合并得分：

$$\text{RRF\_Score}(d) = \sum_{c \in \{\text{Alias}, \text{FTS5}, \text{Vector}\}} \frac{w_c}{k + \text{rank}_c(d)} \quad (k = 60)$$

取 RRF 排名前 30 的候选分块，送入本地 GPU 运行的 **BAAI/bge-reranker-v2-m3**（Apache-2.0）交叉编码器对 `(Query, Candidate_Chunk)` 进行深度注意力交互打分：
* **同名异物消歧**：在重排阶段，由于输入了候选笔记的完整上下文（例如画作《冷链》的上下文是“当代艺术展览、油画布”，而查询是“生鲜食品运输温度控制”），Cross-Encoder 会将画作《冷链》的相关性得分压低至接近 0，从而精准拦截字面误连！
* **低置信度主动弃权（Abstention Mechanism）**：若重排后最高得分低于校准阈值 $\tau_{\text{abstain}}$，系统直接返回空链接列表 `links: []` 或明确回答“现有个人图书馆中未找到有证据支撑的资料”，**绝不强行凑数生成虚假关联**。

### 7.3 强制溯源的 RAG 与跨文档知识发现契约

1. **AI 生成内容 100% 绑定原始证据锚点**：
   * 无论是对单本书/多门课程做 RAG 问答，还是生成跨文档综述，提示词与后置校验器强制要求每个论断必须附带 `[ref: <asset_id>#<locator>]`。
   * **后置确定性核验（Post-Generation Verification）**：网关脚本在向用户展示结果前，自动用正则表达式提取所有 `[ref: <asset_id>#<locator>]`，核对该 `asset_id` 是否在本次检索召回的 `Top-K` 候选白名单内（完全复用 `sandbox/verify_research.py` 中 `validate_response` 的白名单拦截逻辑）。任何指向白名单之外或伪造页码/时间戳的引用，直接触发拦截警告！
2. **隐私边界驱动的模型路由（Privacy-Aware Model Routing）**：
   * **`privacy: private`（默认所有个人笔记、私人扫描件、内部资料）**：**100% 锁定本地处理**。检索、重排全部在本地 RTX 5070 Ti 完成；若需生成摘要或分类建议，调用本地部署在 RTX 5070 Ti 上的开源大模型（如通过 `llama.cpp` / `Ollama` 运行 `Qwen2.5-14B-Instruct` 或 `DeepSeek-R1-Distill-Qwen-14B`，Q4_K_M 量化显存占用约 `9~10 GB`），或直接展示检索出的原文证据片段供人工阅读，**零字节出网**。
   * **`privacy: public` 或 `synthetic`（明确标记为公开出版物、公开论文、合成测试数据）**：在获得用户任务级显式授权（如命令行携带 `--send` 标志）后，才允许将脱敏后的文本块（剔除本地路径与个人笔记上下文）经 `tools/gateway.py` 发送给国产大模型 API（DeepSeek / Kimi / GLM / MiMo）进行长上下文深度精读对比。

---

## 8. 多端访问、同步冲突、安全与备份方案（任务 8）

### 8.1 多端访问架构（Windows 工作站 + 鸿蒙 OS 手机）

结合 [R08-safety.md](docs/research/R08-safety.md) 与 [R04-library.md](docs/research/R04-library.md) 的调查，针对「Windows 电脑 + 鸿蒙 OS 手机」的跨端访问采取**分层分级访问设计**：

| 资产类型 | Windows 桌面端访问方式 | 鸿蒙 OS 手机端访问方式 | 离线与断网降级行为 |
|---|---|---|---|
| **Obsidian 核心笔记与来源卡**<br>*(Vault `< 1GB`)* | Obsidian 桌面客户端原生读写；唯一建议生成与批准发布写入端。 | 1. **首选**：经实机验证的 Obsidian 客户端 + **Obsidian Sync Standard**（端到端加密，1GB 容量上限正好匹配只放纯文本笔记的架构）。<br>2. **备选（若鸿蒙环境为兼容层）**：Syncthing（仅在证实后台与目录权限可靠时）。<br>3. **兜底降级**：手机端任意支持 UTF-8 离线保存的 Markdown 编辑器，单条独立文件（`<UUID>.md`）捕获后经本地交接导入桌面。 | 手机完全离线可随时新建 `<UUID>.md` 捕获灵感，也可全文查阅所有已同步的来源笔记、书籍章节大纲与课程字幕摘要。 |
| **学术论文与精读 PDF**<br>*(Zotero 管理)* | Zotero 10 桌面端 + Obsidian `zotero://` 联动。 | 手机端默认在 Obsidian 中查看该论文的 `type: source` 笔记（含标题、作者、摘要、已提取的高亮段落与页码）。对于近期急需在手机上通读全文的少量 PDF，可按需拷入手机本地阅读目录或使用获批的 Zotero 存储同步。 | 手机端来源笔记明确显示 `availability: desktop_only` 或 `mobile_cached`，绝不发生点击死链或静默消耗流量下载。 |
| **出版级电子书与长篇图文**<br>*(Calibre 管理)* | Calibre 9 桌面端 / 桌面阅读器。 | **家里局域网 Wi-Fi 下**：桌面端按需开启 **Kavita** 或 **Calibre Content Server**，手机直接用系统浏览器或 OPDS 阅读器流式阅读，零本地空间占用；外出前可从 Web 端一键下载单本 EPUB（通常仅 2~10MB）到手机本地。 | 电脑关机时，手机仍可在 Obsidian 中检索全库书目与读书笔记。 |
| **大型视频课程**<br>*(单门 10GB~100GB)* | 桌面本地播放器（MPV / PotPlayer）通过 `kos://` 协议按时间戳秒开。 | **不追求在手机上同步数 TB 原始视频**。手机端在 Obsidian 中阅读该课程的结构化来源笔记与关键时间戳转录文稿；若某几集需要在通勤路上观看，手工按需传输压缩副本至手机。 | 彻底避免为了在手机上看一集视频而搭建复杂高耗电的 24 小时家庭转码服务器。 |

### 8.2 同步冲突预防与故障自愈机制

为根除双端同步最常见的「文件覆盖丢失」与「数据库损坏」顽疾，系统从架构上实施五条铁律：

1. **禁止二进制数据库进入实时同步流**：`asset_registry.sqlite`、`zotero.sqlite`、Calibre `metadata.db` 以及 LanceDB 向量目录**一律排除在 Obsidian Sync / Syncthing / 网盘同步列表之外**（写入 `.gitignore` 与同步忽略规则）。只有纯文本 Markdown、JSON Canvas 和不可变单文件审批回执允许跨端传输。
2. **捕获文件一人一档（One-Capture-One-UUID-File）**：手机与桌面新建灵感或摘录时，每次均生成独立的新文件 `inbox/<UUIDv4>.md`，**严禁多设备向同一个 `Daily-Inbox.md` 末尾并发追加文本**。从源头消除 95% 的并发写冲突。
3. **单一写入者发布与 `input_hash` 乐观锁（Single-Writer & Optimistic Locking）**：
   * 手机端只负责「新建捕获」和「只读浏览已批准关系」，不运行后台 AI 批量改写。
   * 桌面端发布器在将人工批准的分类/链接写回 Markdown Frontmatter 之前，**必须重新读取当前磁盘文件的原始正文字节并计算 SHA-256**，与生成建议快照时的 `input_hash` 和 `source_revision` 比对（已在 `sandbox/verify_research.py` 的 `approval_decision()` 中严格实现并通过 278 次异常拦截测试）。
   * 若在桌面生成建议期间，用户在手机上又修改了该笔记正文，哈希比对将立即拒绝自动写入，将该笔记状态置为 `ai_status: conflict`，完整保留双端文本供人工合并。
4. **回执先行与幂等恢复（Write-Ahead Approval Receipt）**：人工点击批准时，先将不可变回执 `receipts/<review_ref_uuid>.json` 落盘，随后再原子更新目标 Markdown 的属性与 `review_ref` 指针。若中途断电或进程崩溃，重启后扫描器对比回执与笔记中的 `review_ref`：未应用的孤立回执可安全重放（相同决定重放幂等），绝不产生重复链接。

### 8.3 3-2-1-1-0 数据备份与灾难恢复方案（`restic` + 4TB HDD + 11TB 百度网盘）

> [!CAUTION]
> **同步不是备份！** 如果你在 Obsidian 中误删了一篇核心研究笔记，或者某个失控脚本批量清空了 YAML 属性，同步服务会在几秒钟内把「删除/损坏」忠实地传播到你的所有设备上。必须建立**与同步通道完全物理隔离的版本化加密备份体系**。

我们基于现有的 **4TB HDD** 与 **11TB 百度网盘**，采用开源 **`restic v0.20.0`（BSD-2-Clause）** 构建工业级备份架构：

| 备份层级与对象 | 备份频率与目标 RPO / RTO | 存储介质与路径 | 加密与保留策略（Retention Policy） |
|---|---|---|---|
| **Backup Set A：核心知识库与注册表**<br>*(Obsidian Vault + Approval Receipts + Controlled Vocab + SQLite 在线备份快照 + Zotero/Calibre 元数据与核心书库)* | **每日自动增量快照**<br>RPO $\le 24\text{ 小时}$<br>RTO $\le 30\text{ 分钟}$ | **本地主备**：4TB HDD (`G:/Backup/restic-kos-core`)<br>**异地冷备**：将加密后的 restic repo 镜像同步至 11TB 百度网盘 (`/KnowledgeOS-Restic-Encrypted/`) | `restic` 原生 **AES-256-CTR + Poly1305-AES** 端到端加密。保留策略：`--keep-daily 30 --keep-weekly 12 --keep-monthly 24 --keep-yearly 5`。即使百度网盘账号泄露，攻击者面对无主口令的 restic 数据块也无法解密任何文件名或一个字节的正文。 |
| **Backup Set B：派生解析成果缓存**<br>*(Docling 解析出的 PDF Markdown + Whisper 转录出的课程字幕 `.srt`/`.json`)* | **每周或批处理完成后增量快照**<br>RPO $\le 7\text{ 天}$ | 4TB HDD (`G:/Backup/restic-kos-parsed`) + 百度网盘加密镜像 | 虽然派生缓存理论上可从原始 PDF/视频重新跑 GPU 生成，但数百小时视频转录与数千本 PDF 解析耗费了大量 GPU 算力与人工校对心血，备份这一层（体积仅数百 MB 至数 GB）可节省数天的重建时间。 |
| **Backup Set C：库外大型原始资产池**<br>*(Tier 1 SSD 上的 4TB 电子书、论文 PDF、在学视频)* | **双副本分级保护**<br>入库批处理后同步 | 4TB HDD 冷归档区 + 11TB 百度网盘分卷加密归档 (`7z -mhe=on -p` 加密目录名与内容) | 借助 `asset_registry.sqlite` 中记录的每个文件 `sha256` 清单（Manifest），任何时候从 HDD 或百度网盘恢复大文件后，运行校验脚本即可 100% 确认字节无静默比特腐烂（Bit Rot）。 |

* **恢复演练强制要求（Monthly Restore Drill）**：
  * SQLite 数据库备份前必须先调用 Python `sqlite3.Connection.backup()` 生成一致性快照文件，再交由 `restic backup` 打包，避免备份正在写入的 WAL 脏文件。
  * 每月执行一次自动化恢复校验脚本：从 4TB HDD 的 restic 仓库抽取最新快照恢复到临时隔离目录 `sandbox/restore_drill/`，自动校验文件总数、所有笔记与回执的 SHA-256、以及索引可重建性（对齐 [R08-safety.md](docs/research/R08-safety.md) 的合成恢复检验逻辑）。
  * **主密码与恢复密钥离线保管**：restic 仓库口令与 Obsidian Sync 端到端加密口令除保存在本地密码管理器（如 KeePassXC）外，必须**纸质抄写一份保存在家庭物理安全位置**，防止单点遗忘导致灾备彻底锁死。

---

## 9. 分阶段实施路线图（Roadmap）

为防止过度设计（[R11-red-team.md](docs/research/R11-red-team.md) 首要风险警示），开发团队应严格按照以下四个阶段推进，**每一阶段必须通过门禁验收方可进入下一阶段**：

| 阶段 | 核心目标 | 交付物与开发任务 | 明确禁止事项（Guardrails） |
|---|---|---|---|
| **Phase 1：基线契约、只读盘点与薄索引底座**<br>*(Week 1 - Week 2)* | 打通「零插件 Obsidian + 本地资产注册表 + 稳定 UUID 映射 + 独立备份」闭环 | 1. 落地 `asset_registry.sqlite` 表结构（`works`, `assets`, `asset_locations`, `asset_chunks`）与 `config/roots.local.json`。<br>2. 扩展 `tools/audit.py` 为只读注册与三级漏斗去重工具（仅输出重复候选清单与注册记录，不改原文件）。<br>3. 实现 Zotero 与 Calibre (`calibredb list --for-machine`) 的只读元数据适配器，支持按需为选中条目生成符合 `DATA_STANDARD_V0.1` 的 `type: source` 来源笔记。<br>4. 在 4TB HDD 上初始化 `restic` 加密备份仓库并完成首次恢复演练；在鸿蒙真机上完成独立实验库离线捕获与同步通道实测。 | 禁止在此阶段对全盘文件做 OCR 或跑大模型；禁止移动或自动删除用户原有硬盘与网盘中的任何文件；禁止安装未验证的社区插件。 |
| **Phase 2：全文检索与本地 GPU 按需解析管线**<br>*(Week 3 - Week 4)* | 释放 RTX 5070 Ti 算力，打通 PDF 深度解析、视频课程字幕转录与中文 FTS5 检索 | 1. 集成 `pypdf`（快速提取）+ **Docling**（深度 GPU 版面/表格/公式转 Markdown）+ **Tesseract**（轻量 OCR）按需解析队列。<br>2. 集成 `ffprobe` + **whisper.cpp (CUDA)** 视频课程音频抽取与时间戳分块转录管线。<br>3. 集成 SingleFile + Obsidian Web Clipper 网页双轨归档工作流。<br>4. 构建 `jieba` 预分词 + SQLite FTS5 (`unicode61` + `trigram`) + 别名确定性匹配的多通道关键词检索 CLI/本地审查视图。 | 禁止对 TB 级冷视频做无差别全量自动转录（必须由用户将课程移入 `courses_hot` 或显式加入队列才转录）；所有解析产物只写 `derived_index/`，绝不回写污染原文件。 |
| **Phase 3：混合语义检索、重排与强制溯源 RAG**<br>*(Week 5 - Week 6)* | 引入本地向量与 Cross-Encoder 重排，解决同义改写漏召回与同名异物误连 | 1. 在 RTX 5070 Ti 上本地部署 `BAAI/bge-m3` 嵌入模型与 `BAAI/bge-reranker-v2-m3` 重排模型，建立 LanceDB / `sqlite-vec` 本地向量索引。<br>2. 实现三通道 RRF 融合 + Cross-Encoder 重排 + 低置信度主动弃权管线。<br>3. 在留出盲测集（隐藏标题词的同义改写样本与同名异物反例）上对比纯字面基线与混合检索的 `Recall@5`、误关联率与人工审核耗时。<br>4. 实现强制绑定 `[ref: asset_id#locator]` 的跨文档问答与灵感自动关联提案器，对接本地不可变审批回执与原子写回守门人。 | 若混合检索在留出盲测集上的 `Recall@5` 和误关联率未显著优于确定性基线，不得强行上线；严禁私人数据（`privacy: private`）未经脱敏与显式授权调用远程公网 API。 |
| **Phase 4：冷热自动流转、多模态扩展与局域网流式阅读**<br>*(Week 7+)* | 完善生命周期自动化运维与多端阅读体验 | 1. 实现 `tools/asset_migrate.py` 冷热分层迁移工具（将完结课程从 4TB SSD 平滑移至 4TB HDD，自动更新 `asset_locations` 并保持 `asset_id` 链接 100% 不断链，同时保留 Tier 0 SSD 上的字幕与全文索引）。<br>2. 按需在桌面端配置 **Kavita** 局域网无侵入阅读服务供手机 Wi-Fi 流式查阅大体积图书。<br>3. 落地 AI 对话精选导入器与结构化数据集 Data Card 自动生成器。<br>4. 建立加密 `restic` 备份仓库向 11TB 百度网盘的定期增量同步与季度灾备恢复演练机制。 | 严禁将百度网盘直接挂载为 SQLite 或 Obsidian Vault 的实时读写盘。 |

---

## 10. 验收标准（Acceptance Criteria）

开发团队在交付各阶段成果时，必须通过以下可量化、可自动化回归的验收门禁（对齐 [TEST_PLAN.md](docs/TEST_PLAN.md) 与 `sandbox/verify_research.py`）：

| 验收编号 | 验收维度 | 测试方法与操作步骤 | 刚性通过标准（Pass Criteria） |
|---|---|---|---|
| **AC-01** | **原文完整性与零破坏**<br>*(Original Immutability)* | 对包含特殊换行（CRLF/LF）、代码块、YAML 分隔线、中文字符的 50 份合成与样本笔记及 20 份库外原始资产（PDF/EPUB/MP4），执行全流程扫描、解析、分类提议、人工批准发布与撤销。 | 1. 库外原始资产文件的 SHA-256 在处理前后 **100% 逐字节一致**。<br>2. Obsidian 笔记正文字节（Frontmatter 之后的部分）SHA-256 **100% 不变**；任何正文篡改尝试被 `approval_decision` 100% 拦截。 |
| **AC-02** | **稳定 ID 与跨盘迁移不断链**<br>*(Location Independence)* | 1. 为一份视频课程（含时间戳引用 `00:17:08`）和一本 PDF（含页码引用 `p.42`）建立来源笔记与概念笔记双链。<br>2. 将该视频文件重命名，并从 `courses_hot` (SSD) 移动到 `courses_cold` (HDD)，更新本地位置表。<br>3. 拔掉/卸载 `courses_cold` 根目录，在桌面和手机端分别查看该来源笔记。 | 1. 所有笔记中的 `source_ref` 和内部链接无需修改任何一行字符，桌面端仍能通过 `asset_id` 准确定位到新路径。<br>2. 根目录卸载或手机端查看时，界面清晰显示“当前设备未挂载原件（位于 `courses_cold`）”，且**笔记内的章节摘要、时间戳转录摘录和页码引用 100% 正常可读**，不触发任何后台自动下载。 |
| **AC-03** | **三级去重与同名异物安全**<br>*(Deduplication Safety)* | 构造测试集：① 两个文件名不同但字节完全相同的 PDF；② 两个文件名完全相同、大小相同但中间修改了 1 个字节的文档；③ 同一本书的 EPUB 版和 PDF 版。运行去重与注册管线。 | 1. ① 被准确识别为同一 `asset_id` 的两个 `ASSET_LOCATION` 副本，**系统未自动删除任何一个文件**，仅输出合并建议清单。<br>2. ② 被全量 SHA-256 准确区分开，分配两个独立 `asset_id`，绝不误判为重复。<br>3. ③ 分配各自独立的 `asset_id`，并正确聚合成同一 `work_id`。 |
| **AC-04** | **多模态解析与锚点溯源**<br>*(Citation & Grounding)* | 1. 输入一份无文本层的扫描版中文 PDF（含表格）和一段 10 分钟教学视频。<br>2. 运行本地 RTX 5070 Ti 解析与转录管线并入库。<br>3. 发起 20 个跨文档检索与 RAG 提问（含 5 个库内根本不存在答案的诱导性提问）。 | 1. PDF 解析出的分块 100% 带有正确的 `page_no`；视频转录分块 100% 带有误差 `< 2 秒` 的 `timestamp`。<br>2. 所有 AI 回答与链接提议中的 `target_id` 和 `[ref: asset_id#locator]` **100% 存在于当次检索召回的白名单中**（零幻觉链接、零越界引用）。<br>3. 对 5 个无答案诱导提问，系统 **100% 触发主动弃权（Abstain）**，不编造出处。 |
| **AC-05** | **中文混合检索质量与性能**<br>*(Hybrid Retrieval Benchmark)* | 在包含 $\ge 10,000$ 个分块（含二字中文专有名词、同义改写如“盈利没钱发工资 $\leftrightarrow$ 现金流”、同名异物如画作《冷链》 vs 物流冷链）的基准集上运行评测。 | 1. 二字中文核心词、同义改写查询的 `Recall@5` $\ge 90\%$，同名异物误关联率经 Reranker + 人工审核拦截后降至 $0\%$。<br>2. 单次混合检索（FTS5 + 向量召回 + RTX 5070 Ti Top-30 重排）端到端响应耗时 **$< 500\text{ ms}$**。<br>3. 删除全部 SQLite 与向量索引目录后，仅凭 Vault Markdown、回执、词典与 `derived_index/parsed/` 缓存，**可 100% 一键确定性重建出完全等价的索引**。 |
| **AC-06** | **隐私零泄露门禁**<br>*(Privacy & Outbound Firewall)* | 将标记为 `privacy: private` 的笔记或包含私有候选上下文的任务送入网关与检索流水线；同时在不带 `--send` 标志下运行批处理。 | **100% 拦截外发请求（零网络出站字节）**；日志文件中零 API 密钥明文、零私人笔记正文、零本地绝对敏感路径泄露（通过 `tests/test_gateway.py` 与 `tests/test_audit.py` 全部断言）。 |
| **AC-07** | **鸿蒙手机跨端与灾难恢复**<br>*(Mobile & Disaster Recovery)* | 1. 手机断网新建 3 条捕获，重启应用；桌面端同时修改另一篇已有笔记并制造 1 条双端同文件并发冲突。<br>2. 模拟 Vault 与 `asset_registry.sqlite` 被意外删除，从 4TB HDD 的 `restic` 加密快照恢复到全新目录。 | 1. 手机断网捕获 100% 留存；并发冲突自动生成冲突副本并拒绝旧 hash 审批，双端文字零丢失。<br>2. 从 `restic` 恢复出的所有 Markdown、回执与资产注册表与灾难前快照 **SHA-256 100% 一致**，实测恢复时间（RTO）$\le 30\text{ 分钟}$。 |

---

## 11. 参考资料与一手核验来源（References）

本报告所有工具版本、许可证、API 行为及实验数据均基于以下可公开核验的一手官方文档、代码仓库与本机实测脚本（核验日期：2026-11-27）：

1. **Knowledge OS 工程内实测与规范基线**：
   - [PROJECT.md](PROJECT.md) · [ARCHITECTURE_V0.1.md](docs/ARCHITECTURE_V0.1.md) · [DATA_STANDARD_V0.1.md](docs/DATA_STANDARD_V0.1.md) · [ENVIRONMENT.md](docs/ENVIRONMENT.md) · [ASSET_AUDIT.md](docs/ASSET_AUDIT.md) · [PLUGIN_SELECTION.md](docs/PLUGIN_SELECTION.md) · [TEST_PLAN.md](docs/TEST_PLAN.md)
   - 本机契约与规模验证脚本：[sandbox/verify_research.py](sandbox/verify_research.py) · [sandbox/scale_check.py](sandbox/scale_check.py) · [sandbox/check_asset_recovery.py](sandbox/check_asset_recovery.py) · [tools/audit.py](tools/audit.py)
2. **数字图书馆、文献与媒体管理工具**：
   - **Zotero**：[Changelog (10.0.9)](https://www.zotero.org/support/changelog) · [Download & Mobile](https://www.zotero.org/download/) · [Attaching Files (Stored vs Linked Files)](https://www.zotero.org/support/attaching_files) · [Sync Documentation](https://www.zotero.org/support/sync) · [Backing Up Zotero Data](https://www.zotero.org/support/zotero_data) · [AGPLv3 License](https://raw.githubusercontent.com/zotero/zotero/main/COPYING)
   - **Calibre**：[What's New (9.19)](https://calibre-ebook.com/whats-new) · [calibredb CLI Reference](https://manual.calibre-ebook.com/generated/en/calibredb.html) · [FAQ on Network Drives & Concurrent Access](https://manual.calibre-ebook.com/faq.html) · [GPLv3 License](https://raw.githubusercontent.com/kovidgoyal/calibre/master/LICENSE)
   - **Kavita**：[Kareadita/Kavita GitHub Repository (v0.9.1.x, GPL-3.0)](https://github.com/Kareadita/Kavita)
   - **Komga**：[gotson/komga GitHub Repository (v1.30.1, MIT)](https://github.com/gotson/komga)
   - **Paperless-ngx**：[paperless-ngx/paperless-ngx GitHub Repository (v3.5.1, GPL-3.0)](https://github.com/paperless-ngx/paperless-ngx)
   - **SingleFile & Karakeep**：[gildas-lormeau/SingleFile (AGPL-3.0)](https://github.com/gildas-lormeau/SingleFile) · [karakeep-app/karakeep (AGPL-3.0)](https://github.com/karakeep-app/karakeep)
   - **Audiobookshelf & Immich**：[advplyr/audiobookshelf (GPL-3.0)](https://github.com/advplyr/audiobookshelf) · [immich-app/immich (AGPL-3.0)](https://github.com/immich-app/immich)
3. **Obsidian 核心功能、API 与社区插件**：
   - **Obsidian 官方帮助与 API**：[Data Storage](https://help.obsidian.md/data-storage) · [Properties](https://obsidian.md/help/properties) · [Bases](https://obsidian.md/help/bases) · [Bases Syntax](https://obsidian.md/help/bases/syntax) · [Search](https://obsidian.md/help/plugins/search) · [Backlinks](https://obsidian.md/help/plugins/backlinks) · [Canvas](https://obsidian.md/help/plugins/canvas) · [CLI](https://obsidian.md/help/cli) · [Plugin Security](https://obsidian.md/help/plugin-security) · [Obsidian Sync Plans & Security](https://obsidian.md/help/sync/plans) · [Obsidian API Type Definitions (v1.14.4, MIT)](https://github.com/obsidianmd/obsidian-api/blob/1.14.4/obsidian.d.ts)
   - **Obsidian Web Clipper & 候选插件**：[obsidianmd/obsidian-clipper (MIT)](https://github.com/obsidianmd/obsidian-clipper) · [RyotaUshio/obsidian-pdf-plus (v0.40.31, MIT)](https://github.com/RyotaUshio/obsidian-pdf-plus/tree/0.40.31) · [mgmeyers/obsidian-zotero-integration (v3.2.1, GPL-3.0)](https://github.com/mgmeyers/obsidian-zotero-integration/tree/3.2.1) · [blacksmithgu/obsidian-dataview (v0.5.70, MIT)](https://github.com/blacksmithgu/obsidian-dataview/tree/0.5.70)
4. **文档解析、OCR、语音转录、检索与备份开源组件**：
   - **Docling**：[docling-project/docling (MIT License, LF AI & Data Foundation)](https://github.com/docling-project/docling)
   - **MinerU**：[opendatalab/MinerU (Apache-2.0 with threshold terms)](https://github.com/opendatalab/MinerU)
   - **pypdf**：[py-pdf/pypdf (v7.2.0, BSD-3-Clause)](https://github.com/py-pdf/pypdf/tree/7.2.0) · [Text Extraction Limits](https://pypdf.readthedocs.io/en/stable/user/extract-text.html)
   - **Tesseract OCR**：[tesseract-ocr/tesseract (v5.5.5, Apache-2.0)](https://github.com/tesseract-ocr/tesseract/tree/5.5.5)
   - **whisper.cpp**：[ggml-org/whisper.cpp (v1.9.6, MIT)](https://github.com/ggml-org/whisper.cpp/tree/v1.9.6)
   - **SQLite FTS5**：[SQLite FTS5 Extension Manual](https://sqlite.org/fts5.html) · [SQLite Copyright (Public Domain)](https://sqlite.org/copyright.html)
   - **Sentence Transformers & LanceDB**：[huggingface/sentence-transformers (v6.3.0, Apache-2.0)](https://github.com/huggingface/sentence-transformers/tree/v6.3.0) · [Retrieve & Rerank Architecture](https://www.sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html) · [lancedb/lancedb (Apache-2.0)](https://github.com/lancedb/lancedb)
   - **Czkawka**：[qarmin/czkawka (MIT for Core/CLI)](https://github.com/qarmin/czkawka)
   - **restic & Syncthing**：[restic/restic (v0.20.0, BSD-2-Clause)](https://github.com/restic/restic/tree/v0.20.0) · [restic Restore Documentation](https://restic.readthedocs.io/en/stable/050_restore.html) · [syncthing/syncthing (v2.1.7, MPL-2.0)](https://github.com/syncthing/syncthing/tree/v2.1.7)
   - **UUIDv4 规范**：[IETF RFC 9562 Section 5.4](https://www.rfc-editor.org/rfc/rfc9562.html#section-5.4)
