# Phase 1 修复报告（第三轮）

日期：2026-11-28。依据：`docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_3.md` 与独立探针 `docs/audit/astra_round3_tests.py`。

起止提交：`9d57445` → `ec91146`。三份审计报告与三套独立探针**原样保留，未改动**。

状态：**C01–C04 已修复并附逐注入点证据；F11 仍为部分完成。待 Astra 独立复审，Phase 2 未启动。** 不自行宣布 Phase 1 通过。

## 1. 修改范围

| 文件 | 改动 |
|---|---|
| `services/vault_core.py` | `Journal` 升级为 schema v2（严格校验、独立 `journal_id`、SHA 绑定）；`recover_journals` 重写为「已生效/未生效/自身半写/未知第三版本」四分类；新增冲突包、归档目录、回执一致性校验、路径边界校验；`relink` 改走事务并新增 `relink_history`/`derived_revision`；`revoke` 改为按审批写入基线逐字段比对；`propose` 修正复用已消费提议的状态 |
| `tests/test_audit_round3.py` | 新增 24 项 C01–C04 + 恢复入口加固 + D01 回归 |
| `tests/test_audit_round2.py` | 按审计要求加强 R2（每边界明确状态表）与 R5（断言真实安全属性） |
| `tests/test_lab.py` | F03 按 C04 精确语义拆分：用户自有字段可撤销并保留；受管字段被改则拒绝 |
| `sandbox/r3_evidence.py` | 新增逐注入点证据脚本 |
| `sandbox/demo_e2e.py` | 改为在临时副本运行，不再改动交付库 |
| `.gitignore` | 忽略测试临时目录 |

## 2. C01 / P0 · 恢复覆盖合法新编辑

**根因**：`recover_journals` 的 `else` 分支把「当前字节 ≠ 原版本 且 ≠ 目标版本」一律当作半写，直接用 `original` 覆盖。合法编辑同样满足该条件，于是被静默丢弃。审计实测 `edit_preserved=false`。

**修复**：改为四分类，只有**能证明是自己造成的**才写回。

| 当前字节 | 判定 | 动作 |
|---|---|---|
| == 目标版本 | 已生效 | 仅补记账 |
| == 原始版本 | 未生效 | 重新过完整审批门禁后才发布 |
| 空 或 目标版本的前缀 | 我们自己的中断写 | 还原原始版本 |
| 其他任意第三版本 | **未知** | **不触碰笔记**，写冲突包（当前+原始+拟写+meta），回执置 `conflict`，日志归档 |

`System/conflicts/<journal_id>/` 内含 `current.bin`/`original.bin`/`intended.bin`/`meta.json`（`meta.json` 记三份 SHA，最后写，其存在即代表套件完整）。恢复若再次中断，日志仍在活动区，重跑可重算；套件写入是确定性的，重复写入不产生分歧。

**修复前**（探针基线）：`{"edit_preserved": false, "recovered_from_journal": 1}`
**修复后**：`{"edit_preserved": true, "conflicts": 1}`

逐例证据（`reports/astra3/r3_evidence.txt`）：

| 案例 | 期望 | 实际 | 字节一致 |
|---|---|---|---|
| 日志落盘后用户追加正文 | 保留当前版本，conflict=1 | `conflicts:1`，`ai_status:pending`，`current.bin`=用户版本 | **是**（`549e1884…` 前后相同） |
| 用户改属性形成完整版本 | 保留该版本 | 保留，`understanding:can_explain` 生效 | 是 |
| 截断为 0 字节 | 还原原始版本 | `recovered_from_journal:1` | **是**（`a62baf80…`） |
| 半写 12 字节前缀 | 还原原始版本 | `recovered_from_journal:1` | **是** |
| 删除后重建同路径 | 保留重建版本 | `conflicts:1`，字节不变 | **是** |
| 冲突处理期间再次编辑 | 再次编辑仍保留 | 不覆盖，进入新冲突 | 是 |

## 3. C02 / P1 · 日志重放绕过候选与词表校验

**根因**：`original_sha` 分支直接写 `new` 字节并标记 applied，绕过了 `apply_receipt` 中的 `check_vocab`、候选存在性与版本、隐私与源修订校验。

**修复**：区分两种语义。
- **已生效（当前字节 == 目标版本）**：只补记账。若回执缺失/损坏/身份不符 → 隔离，不声称成功。
- **未生效（当前字节 == 原始版本）**：**委托 `apply_receipt(expected_status='pending')`**，与正常审批使用同一门禁；任一校验失败即标记 `stale` + 归档，不发布。发布后核对实际字节 == 目标 SHA，不符同样判失败。

回执 / 日志均按不可信持久输入处理：`receipt_id`、`note_id` 必须与日志一致；回执缺失、JSON 损坏、`review_ref` 不匹配一律不发布。日志校验失败的，其 `receipt_id` 进入 `blocked_receipts`，**阻止回执循环绕过日志把同一事件补发**。

**修复前**：`status: approved`，`links: ["[[Notes/27…|现金流]]"]`（指向已删除候选）
**修复后**：`status: pending`，`links: null`，`skipped_terminal: 1`，回执 `stale`

| 案例 | 断言 | 实际 |
|---|---|---|
| 候选删除 + 词表改动 | 不发布、不变 approved、无链接 | `pending`，`related` 空，回执 `stale`，`journals_reapplied:0` |
| 回执缺失 | 不得声称成功 | `journals_completed:0`，隔离 1，`pending` |
| 回执损坏 | 隔离不发布 | 隔离 1，`pending` |
| 审批已撤销 | 禁止重放 | `skipped_terminal:1`，`pending` |
| 一切正常（正面对照） | 正常发布 | `approved`，1 条链接，回执 `applied`，活动日志清空 |

## 4. C03 / P1 · 归档日志被当作活动事务重放

**根因**：归档写成同目录的 `<stem>.recovered-<ts>.json`，`glob('*.json')` 仍会扫到，第二次恢复以 `original_sha` 匹配重放旧 `new`。

**修复**：活动日志只取 `System/journal/*.json`（非递归），归档移入 `System/journal/archive/` 子目录，结构上不再被扫到。同时增加**状态闸门**：回执处于 `stale`/`conflict`/`revoked`/`superseded` 时一律不执行，只归档；不以文件名后缀作为唯一判据。

**修复前**：第二次 `recover` → `journals_reapplied:1`，笔记变 `approved`（复活失效决定）
**修复后**：连续三次恢复，第二、三次 `journals_reapplied:0`

三次恢复逐项对比（`r3_evidence.txt` 的 `C03`）：笔记 SHA、回执集合、活动日志数、归档数、冲突包数在 run1/run2/run3 完全一致（`business_state_stable_2/3: true`）。首轮 `conflicts:1`、后续为 0，属首次执行的工作量计数，业务状态未变。

## 5. C04 / P1 · relink 抹掉人工分类

**根因**：`relink` 把重写后的字节写入 `applied_revision`，使「审批写入的版本」等同于「用户后续编辑后的版本」；随后 `revoke` 按该基线安全通过，把用户设置的 `D01` 重置为 `[]`。

**修复**：
- `relink` 不再改 `applied_revision`，新增 `relink_history`（`from_sha`/`to_sha`/时间）与 `derived_revision`。
- 审批时记录 `written_state`（该次审批实际写入的 `type`/`statement_kind`/`domains`/`topics`/`related_targets`）。
- `revoke` 改为**逐字段与 `written_state` 比对**：仅当受管字段仍等于审批写入值才撤销。任一受管字段被人工改过即**明确拒绝**并列出字段名；`related` 按解析后的目标 ID 比对，因此 relink 造成的路径重写不算人工编辑。
- relink 的写入同样走预写日志与事务（`action: relink`），中断可由同一恢复逻辑处理。

**修复前**：`{"domains_after_revoke": []}`（用户 D01 丢失）
**修复后**：`domains_after_relink: ["D01"]`，`revoke` 拒绝：`The note was changed after approval in: domains. Revoke would reset later edits; handle the conflict explicitly.`，`domains_after_revoke: ["D01"]`

基线保护证据：`applied_revision` 前后同为 `1b4412f5…`（`unchanged: true`），`relink_history` 记录 1 条。

补充端到端断言（`test_C04_manual_domains_edit_survives_relink_and_revoke`）：批准 → 人工改 `domains=D01` → 候选改名 → `relink` → `revoke`，**D01 保留**。
正向用例（`test_C04_clean_relink_then_revoke_still_works`）：无人工编辑时 relink 后撤销仍正常，链接清空、`review_ref` 清除。

## 6. 恢复入口加固

| 检查 | 位置 | 结果 |
|---|---|---|
| 日志 schema（字段集合精确匹配、版本号） | `Journal.load` | 不符即隔离 |
| `journal_id`/`receipt_id`/`note_id` 为 UUID；文件名 == `journal_id` | `Journal.load` | 不符即隔离 |
| `original`/`new` 的 base64 解码后 SHA 必须等于记录值 | `Journal.load` | 篡改即隔离 |
| `note_relpath` 必须是相对路径、无 `..`、无反斜杠、非绝对 | `Journal.load` | 不符即隔离 |
| 路径经统一 `self.path()` 边界（越界/符号链接/Junction 检查） | `_journal_note_path` | 拒绝 |
| 回执存在、可解析、`receipt_id`/`note_id` 与日志一致 | `_read_receipt_for_journal` | 不符即隔离且阻断补发 |
| 单项损坏不阻断其他健康事务 | `recover_journals` 逐项 try | 1 项损坏 + 1 项健康 → 健康项照常应用 |

**越界写入曾被真实触发**：修复前 `recover_journals` 直接用 `self.root / journal['note_relpath']` 构造路径，绕过边界检查。用审计同类输入（`../../outside.md`）在本轮基线代码上实测，**在工程根目录生成了完整笔记内容**（已作为本次测试残留被发现并删除，未涉及任何真实数据）。修复后同一输入被隔离，`escaped_file_exists: false`。

## 7. D01 · 附带发现的真实缺陷（非 C01–C04）

**现象**：`propose` 在 `Reviews/<note_id>.json` 内容哈希相同时复用旧提议，同时复用其 `status`。若该提议已是 `consumed`（笔记曾被批准并撤销），笔记当前又没有 `review_ref`，则返回的提议状态为 `consumed`，`approve` 必然拒绝「Stale proposal」——**撤销后的笔记永远无法再次审批**。

**修复**：内容相同仍复用命题 ID（F02 语义不变），但状态一律回到 `pending`；已发布分支仍提前抛错。

回归：`test_D01_revoke_then_repropose_yields_an_approvable_pending_proposal`。

## 8. 测试与执行证据

| 命令 | 结果 | 证据 |
|---|---|---|
| `python -m unittest discover -s tests -v` | **128 tests, OK**，0 失败，0 跳过 | `reports/astra3/unittest.txt` |
| `python tools/lab.py validate` | passed；10 索引 / 12 域 / 8 主题 / 0 插件 / Inbox 13 / 未注册 0 / 回执 4 applied / 未完成日志 0 | `reports/astra3/validate.txt` |
| `python sandbox/verify_lab_delivery.py` | 86 文件；ZIP 恢复 SHA-256 相等；语义检查（含链接可解析）原库与副本均通过 | `reports/astra3/delivery.txt` |
| `python sandbox/verify_research.py` | partial（Phase 0 基线 24/26，非 Phase 1 质量证据） | `reports/astra3/research.txt` |
| `python docs/audit/astra_boundary_tests.py` | exit 0 | `reports/astra3/probe_round1.txt` |
| `python docs/audit/astra_recheck_tests.py` | exit 0 | `reports/astra3/probe_round2.txt` |
| `python docs/audit/astra_round3_tests.py` | exit 0 | `reports/astra3/probe_round3.txt` |
| `git diff --check` | exit 0（排除用户原稿 G02） | — |

测试构成：128 = 62（F01–F12）+ 13（R1–R6）+ 24（C01–C04、加固、D01）+ 29（本轮加强/补充）。

## 9. 三轮探针观察逐条解释

**第三轮（本轮）**

| 探针 | 修复前 | 修复后 | 是否符合安全预期 |
|---|---|---|---|
| C01 覆盖合法编辑 | `edit_preserved:false` | `edit_preserved:true`，`conflicts:1` | **符合**：用户版本原样保留，进入冲突 |
| C02 陈旧日志发布 | `status:approved` + 指向已删候选的链接 | `status:pending`，`links:null`，`skipped_terminal:1` | **符合**：未发布失效决定 |
| C03 归档重放 | 第二次 `journals_reapplied:1`，变 approved | `VaultError: Note not found.` | **符合**：笔记内容是探针写入的 `b'broken'`，按 C01 要求**原样保留**，因此探针自身的 `v.find()` 无法解析而报错。这正是「不得覆盖未知内容」的结果，不是失败。幂等性以 §4 的三次恢复证据与 `test_C03_*` 为准。 |
| C04 relink 洗白编辑 | `domains_after_revoke: []` | `VaultError: … changed after approval in: domains` | **符合**：明确拒绝并报告冲突，D01 保留 |

**第二轮 B01–B06**：B01 `null`、B02 `[[Notes/Readable|现金流]]`、B03 `journals_reapplied:1`、B04 类型先于枚举的 `VaultError`、B05 词表内容变化拒绝、B06 `recovered_from_journal:1` —— 与第二轮交接一致，无回退。

**第一轮 A01–A14**：全部与第一轮交接一致，无回退。A08 仍为 `approval content`（该探针 patch `Path.replace`，实现已改为锁内原地写 + 预写日志，注入点不适用，反证见第二轮报告）。

## 10. 残余风险与未验证事项

1. **半写判定依赖「前缀」启发式**：`空` 或 `目标版本的前缀` 判为自身中断写。若用户恰好把文件截断成目标版本的前缀，会被还原而非当作编辑。概率低且不改动内容语义，但属启发式而非证明。其余任何情况一律进入冲突，不会静默覆盖。
2. **旧的 v1 日志不再解释**：schema 升到 v2 后，上一版本写下的 v1 日志会被隔离而非重放。这是有意的安全取舍（宁可不执行），但升级时若存在未完成事务需要人工查看。
3. **掉电耐久仍未验证**：仅 `flush()`，无 `fsync`；日志与笔记同卷，卷损坏时两者同失。本轮证明的是**进程中断**可恢复。
4. **冲突需人工处理**：`System/conflicts/` 下的套件不会自动合并或删除，需人工裁决。
5. **F11 部分完成**：「待审核」「未处理」视图仍均筛 `pending`，未区分「未生成建议 / 已生成建议 / deferred」。
6. **F04 路径替换窗口**：静态检查到打开文件之间仍有窗口，未提供句柄级证据。
7. **F06 YAML 子集**：`parse_meta` 为手写子集，折叠块 `>`、尾部换行、嵌套未知属性语义未完整保持。
8. **F07/F08**：正则中和与路径黑名单不等于完整安全证明；`~/x`、`%USERPROFILE%` 未覆盖。
9. **未执行**：GUI（Bases/双链/Properties）、真实模型质量、手机、鸿蒙、独立介质、人工时长。全部沿用未验证标注。
10. **质量指标**：Phase 1 留出集领域准确率 2.5%，未达执行书门槛；非本轮范围，仍是验收阻断项。

## 11. 提交范围

提交 `ec91146`（起 `9d57445`）。本轮提交仅含：`services/vault_core.py`、`tests/test_audit_round2.py`、`tests/test_audit_round3.py`、`tests/test_lab.py`、`sandbox/r3_evidence.py`、`sandbox/demo_e2e.py`、`.gitignore`、本报告与 `docs/audit/ASTRA_REVIEW_HANDOFF.md`。

同时纳入版本控制（**内容未改**）：`docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_3.md`、`docs/audit/astra_round3_tests.py`。

未修改：`docs/audit/ASTRA_PHASE_1_AUDIT.md`、`docs/audit/ASTRA_PHASE_1_REAUDIT.md`、`docs/audit/astra_boundary_tests.py`、`docs/audit/astra_recheck_tests.py`。

交付库 `Knowledge-OS-Lab/` 内容未变（`git status` 干净）；演示脚本改在临时副本运行。未推送远端。
