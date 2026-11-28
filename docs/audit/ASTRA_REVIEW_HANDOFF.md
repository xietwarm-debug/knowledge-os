# ASTRA 复审入口

状态：**待 Astra 独立复审（第四轮）。** 修复由 DeepSeek Harness 完成，未自行宣称 Phase 1 通过。Phase 2 未启动。

**未关闭项（更正上一轮表述）**：上一轮写「尚未关闭的 P0/P1：无」是**不准确**的。第四轮复审证明 C01 未关闭，并新增两项 P0（D01 前缀误判、D02 恢复写入无版本保护）。本轮 D01、D02 与冲突包重跑问题已修复并附字节证据，**仍待复审确认**；**F11 队列语义仍为部分完成，未关闭**。GUI、真实模型质量、操作时长、鸿蒙与独立介质仍未验收。

## 复审入口（按顺序）

1. `docs/audit/ASTRA_PHASE_1_AUDIT.md` — 第一轮（原样保留）
2. `docs/audit/ASTRA_PHASE_1_REAUDIT.md` — 第二轮（原样保留）
3. `docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_3.md` — 第三轮（原样保留）
4. `docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_4.md` — 第四轮（原样保留）
5. `docs/audit/PHASE_1_FIX_ROUND_4.md` — **本轮 D01/D02/冲突包重跑**（先看这份）
6. `docs/audit/PHASE_1_FIX_ROUND_3.md`、`PHASE_1_FIX_ROUND_2.md`、`PHASE_1_FIX_REPORT.md` — 历轮
7. `PHASE_1_REVIEW.md` — 阶段评审

独立探针（四套均未改动）：
`astra_boundary_tests.py`（A01–A14）、`astra_recheck_tests.py`（B01–B06）、`astra_round3_tests.py`（C01–C04）、`astra_round4_tests.py`（D01/D02）。

## 本轮修改位置

| 文件 | 关注点 |
|---|---|
| `services/vault_core.py` | `_resolve_journal`（删除前缀启发式）、`write_conflict_bundle`（按 SHA 追加版本）、`resolve_conflict`（显式裁决 + `expected` 绑定）、`_observe_extra`、终结状态继续吸收新版本 |
| `tools/lab.py` | `validate` 增加 `unresolved_conflicts` |
| `tests/test_audit_round4.py` | 14 项 D01/D02/D03/幂等/正面对照 |
| `tests/test_audit_round2.py`、`tests/test_audit_round3.py` | 旧半写断言改为「冲突保全」语义 |
| `sandbox/r4_evidence.py` | 逐案例字节/SHA 与版本清单证据 |

## 复验命令

```powershell
$env:PYTHONUTF8='1'
cd E:\Work\Knowledge-OS\Knowledge-OS-Codex

python -m unittest discover -s tests -v            # 期望 142 OK，0 跳过
python tools/lab.py validate                       # 期望 passed，unresolved_conflicts []
python sandbox/verify_lab_delivery.py              # 期望 86 文件, ZIP SHA 相等, 语义通过
python sandbox/verify_research.py                  # 期望 partial（Phase 0 基线）
python docs/audit/astra_boundary_tests.py          # exit 0 = 执行完成
python docs/audit/astra_recheck_tests.py           # exit 0 = 执行完成
python docs/audit/astra_round3_tests.py            # exit 0 = 执行完成
python docs/audit/astra_round4_tests.py            # exit 0 = 执行完成
python sandbox/r4_evidence.py                      # 本轮字节/SHA 与版本清单证据
python sandbox/r3_evidence.py                      # 第三轮证据（已按新语义更新）
git diff --check -- . ':(exclude)G02_AI_KNOWLEDGE_DISCOVERY.md'
```

定向复验本轮两项 P0：

```powershell
python -m unittest tests.test_audit_round4.D01PrefixHeuristicTests -v
python -m unittest tests.test_audit_round4.D02RecoveryWriteBindingTests -v
python -m unittest tests.test_audit_round4.D03ConflictBundleRerunTests -v
python -m unittest tests.test_audit_round4.IdempotenceAndPositiveControlTests -v
python -m unittest tests.test_audit_round4 -v      # 14 项
```

## 第四轮探针读数如何解释

| 探针 | 读数 | 解释 |
|---|---|---|
| `prefix` | `edit_preserved: true`，`conflicts: 1`，`recovered_from_journal: 0` | **D01 已关闭**：用户删短后的内容原样保留，三版本保全 |
| `recovery_race` | `edit_preserved: false`，`conflict_snapshots: 0` | **探针测量方式所致**：该探针在「我们的笔记写入」被调用时才模拟编辑器保存。修复后冲突路径**不写笔记**，钩子不触发，磁盘上是探针自己先写的 `new[:8]`。真实场景下的覆盖风险由 `test_D02_*` 三项断言覆盖（编辑器真实落盘时字节完整保留） |
| `conflict_snapshots` | 恒为 0 | 该指标统计 `current.bin`；本轮按复审建议改为哈希命名的 `versions/<sha>.bin`，不再存在 `current.bin`。版本保全以 `r4_evidence.txt` 的 `versions` 清单为准 |

## 需要重点挑战的假设

1. **显式修复是唯一写回通道**：`resolve_conflict(journal_id, choice)` 需人工指定版本。请确认不经此入口时任何路径都不会写被判定为未知的笔记。
2. **`expected` 覆盖是否完整**：`_apply_relink_bytes`、`apply_transaction`、`resolve_conflict` 三处写笔记都传 `expected`。请检查是否还有第四处。
3. **`meta.current_sha` 语义**：`resolve_conflict` 以最后一次观察到的版本为绑定基准。若在冲突后又发生多次编辑，需要先再跑一次 `recover` 吸收最新版本。请评估该流程是否可接受。
4. **归档 vs 活动目录**：冲突事务被归档后，重跑靠「把归档文件放回活动目录」才能再吸收新版本。这是测试构造方式；真实场景中若事件已终结，后续编辑不会进入冲突包，是否需要持续监视？
5. **`v1` 旧日志**：仍被隔离而非重放。
6. **`conflict` 回执吸收新版本的边界**：只在冲突包已存在时吸收，且只追加不发布。请确认不会因此复活已失效的审批。

## 未关闭与未验证

| 项 | 状态 |
|---|---|
| F11 审核队列语义 | **部分完成**，未关闭 |
| 冲突的人工裁决（GUI/CLI） | 仅代码级入口，无用户界面 |
| 掉电耐久（fsync） | 未验证 |
| GUI / 真实编辑器并发 | 未验证（本轮为函数边界注入） |
| 真实模型分类质量 | 未调用 |
| 手机 / 鸿蒙 / 独立介质 | 未验证 |
| 人工操作时长 | 未测量 |
| 质量指标（留出集 2.5%） | 未达执行书门槛，Phase 1 验收阻断项 |
| F04 路径替换窗口、F06 YAML 子集、F07 渲染、F08 路径黑名单 | 沿用既有未关闭标注 |

## 关闭依据

| 项 | 级别 | 状态 | 依据 |
|---|---|---|---|
| D01（C01 残余） | P0 | 已修复待复审 | 删除前缀启发式；空文件/前缀/第三版本一律冲突保全 |
| D02（C01 残余） | P0 | 已修复待复审 | 冲突路径不写笔记；三处笔记写入均绑定 `expected` |
| 冲突包重跑 | P1 | 已修复待复审 | 按 SHA 追加 `versions/<sha>.bin`；重跑保两个用户版本 + 原 + 拟写 |
| C02–C04 | P1 | 保持已修复 | 四套探针复跑无回退 |

最终以 Astra 复审为准。
