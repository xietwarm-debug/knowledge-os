# R10 · 开源复用与升级判据

2026-11-27。以“给一条离线灵感找到能解释的已有笔记”为第一项工作负载。建议先复用原生搜索和 Markdown 读写，以已有本地审计脚本枚举文件元数据；有中文漏召回数据后再考虑全文索引与语义模型。下表区分直接采用、封装复用、参考、不采用，封装条目均为后续候选，尚未安装。

| 需要解决的问题 | 项目、发行 / 可核维护信号、许可 | 集成方式 / 资源 / 替代 |
|---|---|---|
| 结构化分类、链接审核 | Auto Classifier 1.3.0（2025-07-10，MIT）、Autolink 1.1.0（2026-11-11，MIT）；上游 tag、移动声明见[插件矩阵](../PLUGIN_SELECTION.md) | **参考**分类词表和按标题提示，**不采用**自动改标签、自动原文插链。已审核的关系用 Markdown 链接，Obsidian Backlinks 读取；同名或候选不足直接弃权。桌面有实际摩擦再接官方 API。 |
| 关键词检索 | SQLite 运行库 3.53.1（本机 Python 返回）；FTS5 内置扩展，交付代码 public domain。[FTS5 手册](https://sqlite.org/fts5.html) · [许可证](https://sqlite.org/copyright.html) · [上游源码](https://sqlite.org/src/) | **直接采用**原生 Search 供人查找；需要可复验程序化排序时**封装复用**本机 SQLite 做可删索引。每行存 ID、规范化标题/别名和经准许的文本；二字词要单列别名匹配或子串回退。单桌面可运行，手机不携带数据库。 |
| 语义召回及候选重排 | Sentence Transformers v6.3.0（2026-11-11，Apache-2.0），双编码器召回、CrossEncoder 对候选对重排。[发行源码](https://github.com/huggingface/sentence-transformers/tree/v6.3.0) · [两阶段文档](https://www.sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html) | **参考，延后封装**。依赖 Python ML 运行时和模型权重，CPU/GPU、显存、磁盘随模型与分块变化；尚未测量。经批准单机离线小样本比较，待选模型卡需核中文覆盖、权重许可和下载成本。先试别名和热词；引入模型的前提是盲测 Recall@5、审核耗时改善且无假链接。 |
| 大文件索引 | 当前工程 Python 标准库扫描器，基线随工程版本；Python 标准库由 PSF 许可等条款覆盖。[os.scandir](https://docs.python.org/3/library/os.html#os.scandir) · [Python 许可](https://docs.python.org/3/license.html) | **直接采用**只读统计；**封装复用**本地轻量索引记录 ID 和设备路径映射，标题或位置可变。I/O 与可列项数有关；遇占位符、重解析点或权限错误跳过并计数。只在获准的重复候选上哈希。小规模可直接维护 Markdown 来源卡。[R09](R09-asset-audit.md) |
| PDF 文本层 | pypdf 7.2.0（2026-11-26，BSD-3-Clause）。[发行](https://github.com/py-pdf/pypdf/tree/7.2.0) · [提取限制](https://pypdf.readthedocs.io/en/stable/user/extract-text.html) | **封装复用，后续文献阶段**。按需仅解析授权页并记录页码、提取器版本。文本顺序/表格可能错乱；大内容流易耗内存。没有文本层时返回“需 OCR”；首版可用 Zotero 的文献元数据和人工摘录。 |
| 扫描件 OCR | Tesseract 5.5.5（2026-11-26，Apache-2.0）。[发行](https://github.com/tesseract-ocr/tesseract/tree/5.5.5) | **封装复用，延后**。桌面本地 CLI，按页生成图像并装相应语言数据；模型数据与 PDF 渲染器另核许可。单页限制像素/超时，表格公式和中文专名前后人工校核，保留页面坐标。无可接受文本时保留页引用。 |
| 视频字幕 | whisper.cpp v1.9.6（2026-11-23，MIT）。[发行与资源表](https://github.com/ggml-org/whisper.cpp/tree/v1.9.6) | **封装复用，延后**。可在 CPU 本地运行，转录时间/内存随模型而变；需要可读音频与单独模型，字幕时间戳和术语人工复核。优先读取已有授权字幕；不处理整个视频资料盘。 |
| 对话导入 | goossaert/chatgpt-to-obsidian 可查提交 781229f（2026-07-26，BSD-2-Clause）；访问时 latest release 无对应 tag。[固定修订](https://github.com/goossaert/chatgpt-to-obsidian/tree/781229fe955c72ccc4acd08f4f52006ce7ff241c) | **参考，当前不采用**。导出结构随平台变化，分支、重复导入、作者归属易错。若未来单独授权，在隔离目录用合成导出、无网络、本地解析，记录导出格式与消息节点 ID，默认只人工摘选。未接触用户聊天或导出。 |
| 加密版本化备份 | restic v0.20.0（2026-11-19，BSD-2-Clause）。[发行](https://github.com/restic/restic/tree/v0.20.0) · [恢复 API/CLI](https://restic.readthedocs.io/en/stable/050_restore.html) | **封装复用**，待授权介质和保留策略。Windows 桌面按变更数据写独立仓库，恢复到新目录；首次需足够容量，保留口令和独立校验清单。普通离线副本可做额外恢复路径；同步历史独立于该仓库。 |

### 本机小实验揭示的中文召回边界

只用标准库与内存库，将合成字符串“储能电池材料”各插入一行，执行精确 MATCH。SQLite 3.53.1 的结果如下。每格是返回的行数。

| tokenize | 电池 | 电池材 | 储能电池材料 |
|---|---:|---:|---:|
| unicode61 | 0 | 0 | 1 |
| trigram | 0 | 1 | 1 |

```python
import sqlite3

db = sqlite3.connect(":memory:")
for tokenizer in ("unicode61", "trigram"):
    table = "docs_" + tokenizer
    db.execute(f"CREATE VIRTUAL TABLE {table} USING fts5(t, tokenize='{tokenizer}')")
    db.execute(f"INSERT INTO {table} VALUES (?)", ("储能电池材料",))
    for term in ("电池", "电池材", "储能电池材料"):
        hits = db.execute(f"SELECT count(*) FROM {table} WHERE {table} MATCH ?", (term,))
        print(tokenizer, term, hits.fetchone()[0])
```

“电池”是可解释的漏召回反例；数据库装得起来并不能证明中文候选充足。建议先对 ID、别名、短词做显式匹配，再比较 top-k 命中与弃权；仅对排在前列的候选生成关系和理由。

### 有界规模预探

2026-11-27 执行 `python sandbox/scale_check.py`，本机 Python 3.12.14，合成唯一标题/别名，仅内存测试。1k/10k/100k 三档的确定性索引构建分别为 0.002/0.019/0.208 秒，子串候选查询分别约 0/0.001/0.011 秒；SQLite FTS5 构建 0.040/0.030/0.366 秒，末项精确数字别名查询约 0.00008–0.00012 秒，三档均命中目标。每次运行计时可能波动，需看脚本输出而非复制为性能承诺。

这只证明标准库在均匀生成标题上的有限可伸缩性；**没有**读取 Markdown、分析正文、构建中文向量、打开 Obsidian Search/Bases、测内存/磁盘索引、并发/同步或真实语料。100k 子串扫描约 0.011 秒不是复杂检索或用户体验保证。中文 FTS 漏召回仍存在；客户端/真实数据的规模验收保留到 TEST_PLAN S10。

在同一套合成数据上同时记录候选命中、错误写入、首建与增量时间、模型开销和审核时间。上表只有 SQLite 行及本次规模预探完成运行验证，其余项目只核对文档、发布/提交及许可；没有安装、复制第三方源码、下载权重或跑真实资产性能测试。
