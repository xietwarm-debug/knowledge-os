# Phase 1 架构决策记录

日期：2026-11-28。依据：`KNOWLEDGE_OS_PHASE_1_EXECUTION.md` v1.0。本文记录采纳/暂缓、契约差异与真实版本证据，供 Phase 2 复核。

## 1. 执行书到达前的偏差（如实记录）

执行书于本轮才进入工作区。此前 Phase 1 按已批准的 `docs/PHASE_1_HANDOFF.md` 推进，产生以下与执行书不符之处，本轮已修正：

| 项 | 执行书要求 | 到达前状态 | 本轮处理 |
|---|---|---|---|
| W03 远程分类 | 经网关用 DeepSeek Flash 处理 synthetic 分类 | 实验库远程 AI 整体禁用 | 已实现请求级门禁 + 远程二阶段 |
| 「稍后」「撤销」 | W05 必须支持 | 未实现 | 已实现 `defer/reopen/revoke` |
| 演示记录 | ≥12 条跨领域 | 6 条 | 12 条 |
| 来源卡 | 2 个（PDF 页码 + 课程时间戳） | 1 个 | 2 个 |
| 模板 | 五类 | 1 个 | 5 个 |
| 首页入口 | 10 个 | 3 个看板 | 9 个看板 + 首页入口表 |
| 灵感宇宙视图 | 时间流/未处理/待审核/已批准/分类浏览 | 1 个 | 5 个视图 |
| Bookmarks | 启用 | 无 | 已生成 |
| Gemini 归档 | `docs/gemini/` | 在根目录 | 已归档，原位保留 |

## 2. 采纳项与映射

| 来源 | 采纳内容 | 落地位置 | 证据级别 |
|---|---|---|---|
| 执行书 §2 | Schema V1 兼容，`domains/topics` 扁平，≤3 领域，五分面存于词表 | `services/vault_core.py` `validate_note` | 本地测试 |
| 执行书 §2 | 四类关系，理由与方向存回执 | `RELATIONS`，回执 `decision.links` | 本地测试 |
| R01 §4.3 | 十二领域包含/排除边界 | `config/taxonomy_registry.v1.json` `includes` | 文档核查 |
| R01 §7.2 | 24 种子主题候选 | 采用 8 个（有真实实验实体者），其余待实体出现再批 | 保守裁剪 |
| R01 §6.2 | `aliases` 与 `trigger_cues` 分离；负向语境只抑制候选不锁定领域 | `recall()` / `propose()` | 本地测试 |
| R04 §6 | 库外原件 + 薄来源卡；`work/asset/location` 逻辑映射 | 两张合成来源卡 | 仅演示，未实现注册表 |
| 执行书 §6 | `asset://`/`kos://` 不当成可点击功能 | 来源卡只用普通 Markdown 文本 | — |

## 3. 暂缓与拒绝

| 项 | 决定 | 理由 |
|---|---|---|
| 向量/RAG、BGE、LanceDB | 暂缓 | 执行书 §1 明确不在本轮；W04 未暴露确定性召回不足到需要它的程度 |
| OCR/Whisper/Docling | 暂缓 | 无授权真实资料，无需求 |
| restic/HDD/网盘备份 | 暂缓 | 需独立授权介质与口令 |
| Calibre/Zotero 接管 | 拒绝本轮 | 执行书 §6：原始数据库不得热同步 |
| 客户端内一键审批插件 | 暂缓 | 原生 CLI + 建议页可达；未证明原生交互不达标 |
| 自动合并/删除 | 拒绝 | 安全硬门槛 |

## 4. 契约差异（ADR）

**ADR-01：`type` 不含 `observation`。** 早期演示数据曾用 `observation` 作为 type，被校验器拒绝。按执行书 §2，观察通过 `statement_kind` 区分，type 仍为 `idea`。已修正数据，Schema 不变。

**ADR-02：主题数上限 5、领域上限 3 为硬约束。** R01 建议「每篇 1–3 领域」为软约束；执行书 §2 写「普通知识推荐最多 3 个」。实现取硬约束，超限提议被拒绝，由人重新聚焦。

**ADR-03：已发布笔记不再生成新提议。** 执行书 §2「已批准关系可由用户重新编辑，但不能静默重复写入」。实现：`propose` 对已发布记录返回 `already_published`；需重新分类先 `revoke`。

**ADR-04：撤销是追加回执，不是删除。** `revoke` 生成新回执引用原回执，原回执标 `revoked` 并保留，派生字段恢复到 `previous_state`，原文字节不变。

## 5. 真实版本证据

| 项 | 值 | 来源 |
|---|---|---|
| Obsidian 客户端 | 1.15.1（installer 1.13.7） | `obsidian version` 实测 |
| Python | 3.12.14 | `tools.preflight` |
| SQLite | 3.53.1 | Phase 0 实测 |
| 词表版本 | 1.0.0，12 域 / 8 主题 | `System/taxonomy.json` |
| 回执版本 | v2（含 `proposal_snapshot`） | 本轮 |
| 模型 ID | `cn:deepseek-v4.1-flash` 等 6 个 | Phase 0 真实发现 |

外部工具版本（Zotero/Calibre/restic 等）本轮未复核，沿用 R03/R08/R10 的 Phase 0 记录，使用前须重验。
