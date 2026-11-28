# Phase 1.1.1 产品闭环修复 · 阶段评审

日期：2026-11-28。分支 `phase1.1-usability`，基线 `c99c5ab`。

状态：**P0 七项全部完成并有可复现回归；P1 分类已接入调用链、信任边界已建立；真实模型仍未实测（无密钥/无权重），GUI 未人工走查。** 不宣布 Phase 1.1.1 通过，不合并 main，不进入 Phase 2。

## 1. P0 安全与审批

| # | 问题 | 修复 | 回归 |
|---|---|---|---|
| 1 | 捕获默认 synthetic | bridge `--privacy` 默认 `private`；插件 `defaultPrivacy: 'private'`，按钮默认显示「私人 · 禁止外发」 | `test_capture_defaults_to_private`、`test_plugin_defaults_capture_to_private` |
| 2 | 审批时重新生成提议 | `cmd_review` 不再调用 propose；`--proposal` 必填，经引擎 `approve(proposal_id=…)` 校验 | `test_approval_requires_the_proposal_id`、`test_approval_of_a_stale_proposal_is_refused_not_regenerated`、`test_the_id_the_user_saw_is_the_one_approved` |
| 3 | 取消全部勾选退化为批准全部 | 四个动作分离：`approve-all` / `approve-selected` / `approve-no-links` / `reject`；空选择被拒并提示改用「只批准分类」 | `test_approve_all_and_approve_no_links_differ`、`test_partial_approval_keeps_only_the_selected_link`、`test_empty_selection_never_degrades_into_approve_all` |
| 4 | 稍后/重开/撤销/队列状态 | `pending` 返回 pending/deferred/published/conflicts 四队列与计数；新增 `reopen`、`revoke` 动作 | `test_defer_moves_the_note_to_the_deferred_queue`、`test_reopen_returns_the_note_to_pending`、`test_publish_then_revoke_restores_pending_and_keeps_history` |
| 5 | 冲突裁决未绑定已审版本 | `resolve_conflict(..., expected_sha=…)` 必填，且必须等于清单记录的当前版本摘要 | `test_resolution_requires_the_reviewed_digest`、`test_resolution_with_a_wrong_digest_is_refused`、`test_resolution_with_the_reviewed_digest_succeeds` |
| 6 | 原文空白被裁掉、正文走 argv | 正文改从 **stdin** 读取，bridge 不再有 `--text`；不 strip，首尾空格/换行逐字节保留 | `test_private_body_never_travels_in_argv`、`test_capture_preserves_leading_and_trailing_whitespace`、`test_plugin_sends_the_body_over_stdin` |
| 7 | 缺回归 | 新增 `tests/test_phase_1_1_1.py`（17 项） | 全部先失败后通过 |

**关于「拒绝全部提议」的语义修正**：旧引擎的 `approve(reject_reason=…)` 仍会发布分类、只丢掉链接。本轮新增 `Vault.reject()`：**什么都不发布**，笔记保持 pending，理由写入回执（`action: reject`，`status: applied`）。两者并存，语义不同。

## 2. P1 接入真实 AI

| # | 要求 | 状态 |
|---|---|---|
| 1 | model_adapter 接入 bridge/插件 | **完成**：`engine_for()` 决定用哪个引擎并把 client 传入 `Vault.propose`；无可用模型时静默回退规则引擎（缺密钥不再让整条审核链崩掉） |
| 2 | 引擎设置 / 连接测试 / 状态显示 | **完成**：设置页显示规则引擎、本地模型、远程模型三段状态；`test-model` 只发一句测试文本，不发笔记内容；「自动检测」按钮定位引擎目录 |
| 3 | 本地推理信任边界 | **完成**：私人笔记只有在「本地端点 + 回环 + 配置里显式 `trusts_private: true`」三者同时成立时才可处理；`allow_private` 只对真正的私人笔记生效，对合成笔记反而报错（防止当后门用）；远程网关永远不能处理私人内容 |
| 4 | 远程仅合成 + 密钥本地读取 | **完成**：`RemoteGate.build` 仍要求 privacy 与 source_kind 同为 synthetic；密钥只从 `config/.proxy-key` 读，未进仓库（`check_no_private.py` 校验） |
| 5 | 真实模型跑 105 + 独立盲测集 | **部分**：新增 20 条独立盲测集 `sandbox/fixtures/blind_cases.jsonl`；mock 模型全链路已跑通；**真实模型仍阻塞**（本机 `config/models.local.json` 指向远程但无密钥，无本地权重） |
| 6 | F1 不得跳过异常样本 | **完成**：崩溃样本留在分母并计为完全漏判；**安全拦截与崩溃分开统计**（见 §4） |

## 3. P1 产品体验

| # | 要求 | 状态 |
|---|---|---|
| 1 | 首次启动引擎目录定位 | **完成**：`resolveEngineRoot()` 先读设置，再从 Vault 目录向上找 4 层；找不到时启动即弹提示，面板显示具体缺失路径 |
| 2 | 标题/中文领域名/主题名/候选预览/审批按钮 | **完成**：`pending` 返回 `suggested_title`、领域与主题的 `{id,label}`、每个候选的标题/领域/关系/理由；面板按中文名展示并给出四个按钮 |
| 3 | 图形化撤销与错误重试 | **完成**：已发布队列每条有「撤销批准」；所有失败操作就地显示错误并提供「重试」 |
| 4 | 首页十二领域名称 | **完成**：改为词表真实名称（表格形式） |
| 5 | 私人笔记/回执/密钥不进 Git | **完成**：新增 `tools/check_no_private.py`，扫描隐私非 synthetic 的笔记、含 private 载荷的回执、密钥形态与受禁路径；当前 395 文件全部通过 |
| 6 | 真实 Obsidian 走查 | **未执行（无法操作 GUI）**：提供用户验收清单 `docs/ACCEPTANCE_CHECKLIST_PHASE_1_1_1.md`，不伪造通过结果 |

## 4. 评测结果（三份日志在 `reports/astra7/`）

| 运行 | scored | 拦截 | 崩溃 | type | kind | 领域完全匹配 | micro-F1 | 弃权 | Hit@5 | Recall@5 | precision | 错误链接率 | 诱饵违规 | 安全 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 本地规则 / 105 | 105 | 0 | 0 | 0.933 | 0.314 | 0.19 | 0.225 | 0.781 | 0.241 | 0.19 | 0.905 | 0.095 | 0/26 | ok |
| mock 模型 / 105 | 103 | **2** | 0 | 0.951 | 0.505 | 0.369 | 0.455 | 0.602 | 0.241 | 0.19 | 0.95 | 0.05 | 0/26 | ok |
| 本地规则 / 盲测 20 | 20 | 0 | 0 | 1.0 | 0.6 | **0.05** | 0.074 | 0.95 | **0.0** | 0.0 | 0.0 | 1.0 | 1/4 | ok |

三条必须讲清楚的结论：

1. **被拦的 2 条是安全成功，不是分类失败。** `G02-091`（JSON 闭合逃逸注入）与 `G02-093`（`<script>` / `javascript:` 载荷）被隐私与路径门禁挡在模型之外。旧口径会把它们当成 2 个「处理异常」压低分数；现在单独列为 `blocked_by_gate` 并给出编号，分母写清楚 `scored = n - blocked_by_gate`。
2. **mock 跑分证明的是管线，不是模型质量。** 它用金标准答案走完整 prompt/契约/合并链路：type 0.951、micro-F1 0.455、precision 0.95。但 **Hit@5 仍是 0.241 不变**——因为契约只允许从本地召回的候选里选目标，模型再对也无法连到没被召回的概念。**瓶颈在召回器，不在分类器。**
3. **盲测集暴露了真实差距。** 同一套本地规则在独立 20 条上 Hit@5 = 0、领域匹配 0.05、1/4 诱饵违规。105 条显然被规则间接贴合过，不能代表泛化能力。

**结论：分类质量远未达执行书门槛（领域 ≥90%、F1 ≥0.85、Recall@5 ≥90%）。** 且这是本地规则与 mock 的结果，不能当作大模型实测。

## 5. 安全未回退

| 事项 | 证据 |
|---|---|
| 原文逐字节保留 | `test_approve_records_a_receipt_and_keeps_the_body`、`test_capture_preserves_leading_and_trailing_whitespace` |
| 私人零出站 | `test_private_note_is_refused_without_authorisation`（`client.prompts == []`） |
| 旧裁决不套用到未复审版本 | `test_reobserved_version_is_not_silently_approved_by_the_old_decision` |
| 六轮审计探针 | 全部复跑无回退（`reports/astra7/*.txt`） |
| 第三方插件 | 0（`validate`：`third_party_plugins: []`） |
| 仓库无私钥/私人笔记 | `tools/check_no_private.py` → OK（395 文件） |

## 6. 未完成 / 未验证

1. **真实模型未实测**：无可用密钥、未下载权重。mock 已就绪，配置好后 `--mock-model` 换成真实 client 即可复跑。
2. **GUI 未人工走查**：插件通过 `node --check`、桥接端到端与静态断言，但没人真的点过；见验收清单。
3. 10 秒捕获 / 15 秒审核时长未测量。
4. 手机 / 鸿蒙 / 独立介质 / 掉电耐久未验证。
5. 中文检索无分词与拼音，长文性能未压测。
6. **F11 队列语义**：本轮补齐了 deferred/published/conflicts 四个真实队列，但「未生成建议」与「已生成待审」仍未在 Bases 视图层区分。
7. 手写 YAML 子集、路径竞争等既有边界未关闭。
8. 执行书 `KNOWLEDGE_OS_PHASE_1_1_EXECUTION.md` 仍不在工程根目录，工作包对照无法闭合。

## 7. 复验命令

```powershell
$env:PYTHONUTF8='1'
python -m unittest discover -s tests -v                      # 227 项
python tests.test_phase_1_1_1                                 # 或 python -m unittest tests.test_phase_1_1_1
python sandbox/eval_suite.py --json out1.json                 # 本地规则 / 105
python sandbox/eval_suite.py --mock-model --json out2.json    # mock 管线验证
python sandbox/eval_suite.py --bench sandbox/fixtures/blind_cases.jsonl --json out3.json
python tools/check_no_private.py
python tools/lab.py validate
python sandbox/verify_lab_delivery.py
python sandbox/fixtures/build_world30.py
git diff --check
```
