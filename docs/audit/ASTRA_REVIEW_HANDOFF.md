# ASTRA 复审入口

状态：**待 Astra 独立复审（第三轮）。** 修复由 DeepSeek Harness 完成，未自行宣称 Phase 1 通过。Phase 2 未启动。

**尚未关闭的 P0/P1：无。** C01（P0）与 C02/C03/C04（P1）本轮修复，附逐注入点证据。**F11 仍为部分完成，未关闭。**

## 复审入口（按顺序）

1. `docs/audit/ASTRA_PHASE_1_AUDIT.md` — 第一轮审计（原样保留）
2. `docs/audit/ASTRA_PHASE_1_REAUDIT.md` — 第二轮复审（原样保留）
3. `docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_3.md` — 第三轮复审（原样保留）
4. `docs/audit/PHASE_1_FIX_ROUND_3.md` — **本轮 C01–C04**（先看这份）
5. `docs/audit/PHASE_1_FIX_ROUND_2.md` — 第二轮 R1–R6
6. `docs/audit/PHASE_1_FIX_REPORT.md` — 第一轮 F01–F12
7. `PHASE_1_REVIEW.md` — 阶段评审（G1/G4 仍为「修复待复审」）

独立探针（三套均未改动）：
`docs/audit/astra_boundary_tests.py`（A01–A14）、`docs/audit/astra_recheck_tests.py`（B01–B06）、`docs/audit/astra_round3_tests.py`（C01–C04）。

## 本轮修改位置

| 文件 | 关注点 |
|---|---|
| `services/vault_core.py` | `Journal`（schema v2、SHA 绑定、UUID、路径校验）；`recover_journals` / `_resolve_journal` / `_republish_through_gate`（C01、C02）；`active_journal_files` / `_archive_journal` / `TERMINAL_RECEIPT_STATES`（C03）；`write_conflict_bundle`（C01）；`relink` / `_apply_relink_bytes` / `approval_state` / `_assert_revoke_safe`（C04）；`propose` 复用状态修正（D01） |
| `tests/test_audit_round3.py` | 24 项 C01–C04 + 加固 + D01 |
| `tests/test_audit_round2.py` | R2 改为逐边界状态表；R5 改为断言「未发布陈旧决定」 |
| `tests/test_lab.py` | F03 按 C04 语义拆分两条 |
| `sandbox/r3_evidence.py` | 逐注入点证据（SHA + 状态） |

## 复验命令

```powershell
$env:PYTHONUTF8='1'
cd E:\Work\Knowledge-OS\Knowledge-OS-Codex

python -m unittest discover -s tests -v            # 期望 128 OK，0 跳过
python tools/lab.py validate                       # 期望 passed, unfinished_journals 0
python sandbox/verify_lab_delivery.py              # 期望 86 文件, ZIP SHA 相等, 语义通过
python sandbox/verify_research.py                  # 期望 partial（Phase 0 基线）
python docs/audit/astra_boundary_tests.py          # exit 0 = 执行完成
python docs/audit/astra_recheck_tests.py           # exit 0 = 执行完成
python docs/audit/astra_round3_tests.py            # exit 0 = 执行完成
python sandbox/r3_evidence.py                      # 逐注入点 SHA/状态证据
python sandbox/demo_e2e.py                         # 临时副本上的批准→改名→relink→撤销
git diff --check -- . ':(exclude)G02_AI_KNOWLEDGE_DISCOVERY.md'
```

定向复验：

```powershell
python -m unittest tests.test_audit_round3 -v                    # C01–C04 + 加固 + D01
python -m unittest tests.test_audit_round3.C01UnknownVersionTests -v
python -m unittest tests.test_audit_round3.C02ReplayGateTests -v
python -m unittest tests.test_audit_round3.C03IdempotenceTests -v
python -m unittest tests.test_audit_round3.C04RelinkRevokeTests -v
python -m unittest tests.test_audit_round3.RecoveryEntryHardeningTests -v
python -m unittest tests.test_audit_round2 -k R2 -k R5 -v        # 加强后的断言
```

## 需要重点挑战的假设

1. **半写判定是启发式**：只把「空文件」或「目标版本的前缀」认作自身中断写；其余一律进入冲突。请构造「用户编辑恰好形成目标版本前缀」的场景评估风险。
2. **归档目录即隔离**：`System/journal/archive/` 不被非递归 glob 扫到。请确认没有其他代码路径会扫到它。
3. **未生效重放委托 `apply_receipt`**：该路径会再写一份自己的日志并删除。请确认嵌套不会残留。
4. **`written_state` 作为撤销基线**：只在审批应用时写入，缺失时从 `decision` 推导。请检查推导是否等强。
5. **`related` 按目标 ID 比对**：relink 造成的路径重写不算人工编辑。请构造「用户手工删掉一条链接」的场景，确认会被视为冲突。
6. **v1 日志升级**：schema 升到 v2 后旧日志被隔离而非重放。请判断是否可接受。
7. **`blocked_receipts`**：日志不可验证时阻断该回执的补发。请确认没有可绕过的窗口。
8. **C03 探针输出**：本轮 C03 探针报 `VaultError: Note not found.`，原因是笔记内容被探针写成 `b'broken'` 后按 C01 要求原样保留，探针自身无法解析。请确认这是正确行为而非掩盖。

## 已知未关闭与未验证

| 项 | 状态 |
|---|---|
| F11 审核队列语义 | **部分完成**（「待审核」「未处理」仍均筛 `pending`） |
| 掉电耐久（fsync） | 未验证；仅证明进程中断可恢复 |
| 冲突包的人工裁决流程 | 未实现自动合并，需人工 |
| GUI（Bases/双链/Properties） | 未走查 |
| 真实模型分类质量 | 未调用（无密钥） |
| 手机 / 鸿蒙 / 独立介质 | 未验证 |
| 人工操作时长 | 未测量 |
| 质量指标（留出集 2.5%） | 未达执行书门槛，Phase 1 验收阻断项 |
| F04 路径替换窗口、F06 YAML 子集、F07/F08 边界 | 沿用既有未关闭标注 |

## 关闭依据

| 项 | 级别 | 状态 | 依据 |
|---|---|---|---|
| C01 | P0 | 已修复待复审 | 四分类恢复；六类注入点 SHA 一致；冲突包保全三版本 |
| C02 | P1 | 已修复待复审 | 未生效重放走同一门禁；四类失效场景均不发布 |
| C03 | P1 | 已修复待复审 | 归档独立目录 + 状态闸门；连续三次恢复业务状态一致 |
| C04 | P1 | 已修复待复审 | 基线不改写；人工分类保留；撤销明确拒绝并报字段 |
| 恢复入口 | — | 已加固 | schema/UUID/SHA/路径/回执绑定；单项损坏隔离 |
| D01 | 附带 | 已修复 | 撤销后可再次提议并批准 |

最终以 Astra 复审为准。
