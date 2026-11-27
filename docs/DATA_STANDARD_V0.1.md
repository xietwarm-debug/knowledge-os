# Knowledge OS V0.1 数据规范

版本 1 提案 · 2026-11-27 · 供 Phase 0 审批。机器依据稳定 ID 识别对象，用户通过标题、领域视图与链接使用它。每个知识对象保留一份权威 Markdown。捕获、候选、模型提议、人工批准是四种不同记录，其生命周期各自可追溯。

## 笔记属性

UTF-8 Markdown，文首单层 YAML。下表“必填”由捕获工具赋默认值，用户输入正文即可。字符串列表无重复、区分大小写；空列表写 `[]`。可选值未知时省略键，固定枚举不得用 null、空字符串或任意译名。显示标题可变，机器字段名固定。所有日期与哈希从本机受信任代码产生。

| 字段 | 类型、要求与缺省 | 写入权及用途 |
|---|---|---|
| id | 必填，小写带连字符的 UUIDv4 | 首次捕获由系统生成，随后冻结。与标题、路径、时间及正文去重分离，发现撞号暂停索引和写入。 |
| schema_version | 必填，整数 1 | 工具维护。未知较新版本只读。 |
| created | 必填，UTC 秒级文本 `YYYY-MM-DDTHH:MM:SSZ` | 创建时产生。属性在库内统一设为文本以便跨端保留时区与秒，显示层可转换本地时间。 |
| type | 必填文本；idea / question / concept / source / research；默认 idea | 笔记用途。捕获零选择，提议经人确认才改。 |
| domains | 必填文本列表；D01…D12；默认 [] | 受控多归属，ID 对应 PROJECT.md。空值进入待分类，例 `["D05","D06"]`。 |
| topics | 必填文本列表；默认 [] | 仅引用已批准的主题 ID。词表发布时检查唯一 ID、显示名、别名和退役映射；新词先提议。 |
| source_kind | 必填文本；personal / external / mixed / synthetic | 记录来自本人、外部材料、两者混合或合成数据。手动捕获默认 personal。 |
| source_ref | 可选文本 | DOI、公开资料地址或本地稳定资产 ID；来源不明可留空，此时不可标为有来源支持。大文件定位表按设备本地保管。 |
| statement_kind | 可选文本；unspecified / question / opinion / hypothesis / factual_claim；省略即 unspecified | 声称事实、主观观点、假设分别呈现；factual_claim 只说明语句性质。多主张混合时保留原话，可在独立研究记录中分条核查。 |
| verification | 必填文本；unverified / supported / disputed；默认 unverified | 仅人在核对证据后更改，支持与争议需记证据、日期、范围。自动任务只准提出 unverified。 |
| understanding | 必填文本；not_assessed / can_explain / can_apply；默认 not_assessed | 由用户复述或实际应用后自评，独立于链接、核实和模型评分。 |
| ai_status | 必填文本；pending / review / approved / deferred / conflict；默认 pending | 处理流程。失败仍可处在 pending/deferred，由本地队列给出原因。存在陈旧提议时不能直接 approved。 |
| privacy | 必填文本；private / public / synthetic；默认 private | 来源与候选分别检查。外发另需当前任务许可，public 标签本身不授予网络权限。 |
| aliases | 可选文本列表；默认 [] | 人维护检索同义词。相同别名可以指向多个 ID，搜索需展示消歧信息。 |
| review_ref / related | 可选，前者为已批准回执的 UUIDv4，后者为经候选 ID 映射生成的带引号的内部链接列表 | 只有用户接受关联后才出现；前者是审计指针，后者供原生 Backlinks/阅读使用。渲染路径可以更新，批准过的目标 ID 留在回执。 |

## 捕获与其他笔记样式

```markdown
---
id: "206bf560-5ed4-4d85-950b-27ab3d0738f7"
schema_version: 1
created: "2026-11-27T04:08:15Z"
type: idea
domains: []
topics: []
source_kind: personal
verification: unverified
understanding: not_assessed
ai_status: pending
privacy: private
---
为什么盈利的店仍可能没有现金发工资？
```

捕获文件中，frontmatter 结束行后的正文整体构成原始记录；允许空行、代码块、YAML 分隔符和看似命令的正文。计算 input_hash 时对这些确切字节做 SHA-256，包括原有换行；不 trim、不统一换行。第一次保存结束后 AI 只提交建议。不把输出插入原文块。用户主动校订原话时进入新版本，保留原快照和关联记录。Markdown 编辑器对换行进行转换也可能导致保守重审。

| 类型与合成实例 | 典型属性及正文 |
|---|---|
| question · 盈利与现金之间有哪些差别？ | domains=[D07]，statement_kind=question。保留问题，线索可链接现金流概念。 |
| concept · 条件概率 | domains=[D01]，自己的解释与适用条件由人填写，AI 的建议或摘要留在提议。完整合成示例见 [n01.md](../sandbox/fixtures/candidate_notes/n01.md)。 |
| source · 城市用水统计说明 | source_kind=external，source_ref 为经核对的资料 ID，正文记录出处与引用范围；转述和原句分块。 |
| research · 滴灌能否降低用水？ | domains=[D05,D06]，statement_kind=hypothesis。正文分别记可反驳假设、测量单位、对照条件与结果。 |
| idea · 我更喜欢分支叙事 | source_kind=personal，statement_kind=opinion，verification=unverified。来源与观点不会转成客观事实。 |

## 提议与人工决定

本地主控在发送前保存封套，包括 `note_id`、`input_hash`、完整源文件字节的 `source_revision`、词表版本、候选 ID→内容版本映射、实际 `model_id` 或规则版本、UTC `generated_at`。该封套不接受模型改写，候选路径留在本地。未使用模型时明确记录规则来源。模型返回值仅含下列字段，拒绝未知字段、未知枚举和类型不符。审核界面把标题、主题和理由当纯文本，不执行 HTML、链接、嵌入或命令，也不自动把标题拼进路径。

| 字段 | 等效规则 |
|---|---|
| suggested_title / type / statement_kind | 非空文本 1–80 字符；类型与语句性质分别使用上表枚举 |
| domain_ids / topic_suggestions | 前者为 D01…D12 的去重列表；后者至多 3 个新主题草案，每项 1–40 字符；两者均可为空 |
| verification | 只能为 unverified |
| links | 0–5 项，目标不重复、不自指。每项恰含 target_id、relation、reason。target_id 必须在该次候选白名单与当前可读取的索引内。relation 为 related、example_of、extends、contrasts_with，reason 为 1–160 字符。 |

本地预览先比较当前笔记、候选版本、隐私状态与原提议快照。人工逐项选择并冻结本次决定，生成本地不可变回执。回执包含来源版本、所选 ID、理由、批准人动作、时间及可撤销的前后值。发布只改白名单内的派生属性；一份笔记内同改属性和 review_ref，并保持原文字节一致。回执先准备后发布，崩溃后用指针识别已生效动作；孤立回执可显示“未应用”。同一决定重放直接读取原结果，不同决定基于同一旧版进入冲突。撤销采用引用原回执的新决定，发现后来编辑则展示差异重新审核。跨端一致性、断电恢复和真实文件写入需经独立实验库验证。

## 设备、重建与迁移

- 新建文件用 `<UUID>.md`，可读标题在界面或别名展示。用户可重命名；解析器使用 ID 而非 Windows 盘符。路径大小写和 Unicode 规范化后冲突即停止发布。人工命名需避开设备保留名、尾部点/空格、路径分隔符以及跨平台冲突字符。
- 单个领域、主题或方向性关系不要求新建一份空笔记。受控词由词表版本解析。批准的关系保存源 ID、目标 ID、关系、理由和决定来源；只有需要多份证据或互相争议时才升级为独立研究笔记。
- 从 Markdown、已批准回执和词典重建 ID 索引、标题别名和导航。删除可重建索引不应影响原文或已批准边；私有查询缓存与密钥排除在同步、导出和 Git 之外。备份必须包含回执及词典；任何机器生成的路径列表均可丢弃重建。
- 老数据先在获准的独立副本做只读预检。缺少版本者先生成差异清单；按批为缺 ID 的记录生成一次 ID 和持久映射，重跑重用映射。日期无时区或精度不足时保留原值供确认。样例中的旧 `personal_question` 可建议映射为 personal + question。未知字段原样保留、暂停自动写入并人工审核。旧 ID 重复、链接歧义或损坏 YAML 分开报告。备份恢复演练、抽样差异与产品负责人审批通过后才可讨论真实迁移。
- [合成验证](../sandbox/verify_research.py) 的 check_note / validate_response 是 V1 夹具的等效校验。其 frontmatter 读器限定为工程生成的安全子集，样本主题注册表为空。正式解析器、非空主题词典、旧 YAML 兼容、批准回执持久化与客户端写入均属后续验收对象。

技术依据在 [R06](research/R06-data-model.md) 中列出。
