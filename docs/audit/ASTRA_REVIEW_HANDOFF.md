# ASTRA 复审入口

状态：**待 Astra 独立复审（第二轮）。** 修复由 DeepSeek Harness 完成，未自行宣称独立验收通过。Phase 2 未启动。

## 复审入口（按顺序）

1. `docs/audit/ASTRA_PHASE_1_AUDIT.md` — 第一轮审计（原样保留）
2. `docs/audit/ASTRA_PHASE_1_REAUDIT.md` — 第二轮复审（原样保留）
3. `docs/audit/PHASE_1_FIX_REPORT.md` — 第一轮 F01–F12
4. `docs/audit/PHASE_1_FIX_ROUND_2.md` — **本轮 R1–R6**
5. `docs/audit/PHASE_1_REGRESSION_RESULTS.md` — 第一轮命令与观察
6. `PHASE_1_REVIEW.md` — 阶段评审（G1/G4 仍为「修复待复审」）

独立探针（均未改动）：`docs/audit/astra_boundary_tests.py`（A01–A14）、`docs/audit/astra_recheck_tests.py`（B01–B06）。

## 本轮重点修改文件

| 文件 | 关注点 |
|---|---|
| `services/vault_core.py` | `Journal` / `write_journal` / `apply_transaction` / `recover_journals`（R1、R2）；`_index_by_id` 容错 + `pending_registrations`（R3）；`link_for` / `resolve_link` / `relink`（R4）；`vocab_digests` / `check_vocab`（R5） |
| `services/remote_gate.py` | `merge_remote` 类型先于枚举（R6） |
| `tools/lab.py` | `relink` 子命令；`validate` 增加 `pending_registrations`、`unfinished_journals`、`meaning` |
| `tests/test_audit_round2.py` | 13 项 R1–R6 回归 |

## 可直接执行的复验命令

```powershell
$env:PYTHONUTF8='1'
python -m unittest discover -s tests -v            # 期望 103 OK
python -m unittest tests.test_audit_round2 -v      # 期望 13 OK（R1–R6）
python tools/lab.py validate                       # 含待注册队列与未完成日志
python tools/lab.py relink                         # 按回执 target_id 重建链接
python sandbox/verify_lab_delivery.py              # ZIP + 链接可解析语义检查
python sandbox/r1_evidence.py                      # R1 字节级恢复证据（SHA-256）
python sandbox/demo_e2e.py                         # 批准→改名→relink→撤销演示
python docs/audit/astra_boundary_tests.py          # exit 0 = 执行完成
python docs/audit/astra_recheck_tests.py           # exit 0 = 执行完成
git diff --check -- . ':(exclude)G02_AI_KNOWLEDGE_DISCOVERY.md'
```

### 本轮针对 R1–R6 的定向复验

```powershell
python -m unittest tests.test_audit_round2 -k R1   # 半写/截断/写后异常
python -m unittest tests.test_audit_round2 -k R2   # 撤销四个落盘边界
python -m unittest tests.test_audit_round2 -k R3   # 原生笔记共存 + 注册队列
python -m unittest tests.test_audit_round2 -k R4   # 改名后链接可解析 + relink
python -m unittest tests.test_audit_round2 -k R5   # 缓存/磁盘词表内容变化
python -m unittest tests.test_audit_round2 -k R6   # 非字符串枚举降级
```

## 需要重点挑战的假设（本轮新增）

1. **R1 事务日志的边界**：日志与笔记同卷。若卷本身损坏，日志一并丢失——本轮只证明**进程中断**可恢复，不证明断电/掉电耐久。请以真实断电或 `fsync` 缺失挑战。
2. **R1 「半写」判定**：恢复以「字节 ≠ 原 SHA 且 ≠ 新 SHA」判定半写并还原原始版本。请构造「编辑器在日志之后写入合法新内容」的场景，确认不会被误判覆盖。
3. **R2 幂等**：恢复两次结果一致。请检查 journal 重命名留档（`.recovered-*.json`）是否会造成重复计数。
4. **R3 容错边界**：解析失败即视为未注册。请构造「有 frontmatter、有 id、但枚举非法」的文件，确认它仍被**大声拒绝**而不是静默入队。
5. **R4 链接形式**：改为 `[[<相对路径>|<别名>]]`。请确认 Obsidian 对带空格中文路径的解析（未 GUI 验证）。
6. **R4 relink 副作用**：relink 会更新回执 `applied_revision`，使撤销仍可进行。请判断这是否削弱了「审批后人工编辑检测」。
7. **R5 摘要范围**：只覆盖 `domains` + `approved_topics`。若审计认为 `constraints` 或 `vocab_version` 也须绑定，请指出。
8. **R6 降级**：任何契约违规都整份拒绝并保留本地建议。请确认这是否掩盖了可利用的部分合法输出。

## 残余问题（本轮）

- **F11 部分完成**：「待审核」「未处理」视图仍均筛 `pending`，未完成审核队列语义（未生成建议 / 已生成 / deferred 三者不可区分）。
- 掉电耐久、GUI、真实 API、手机、独立介质恢复均未验证。
- 质量指标（留出 2.5%）未达执行书门槛。
- F04/F06/F07/F08 的既有边界保留，未见回退。

## P0/P1 关闭依据（本轮）

| 级别 | 项 | 状态 | 依据 |
|---|---|---|---|
| P0 | R1（F01 重开） | **已修复待复审** | 预写日志；半写/截断 SHA 一致（`r1_evidence.txt`） |
| P1 | R2（F03 重开） | **已修复待复审** | 四边界注入 + 幂等 |
| P1 | R3（F05 未完全） | **已修复待复审** | 共存测试 + 注册队列 |
| P1 | R4（F06 未完全） | **已修复待复审** | 路径链接 + relink；GUI 未验证 |
| P1 | R5（F02 子项） | **已修复待复审** | 缓存/磁盘双摘要 |
| P1 | R6（F10 未完全） | **已修复待复审** | 类型先于枚举 + 全流程降级 |

**开发方判定：R1–R6 均已修复并附证据，F11 部分完成。** 最终以 Astra 复审为准，不自行宣布通过。
