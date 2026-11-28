# ASTRA 复审入口

状态：**待 Astra 独立复审。** 本轮修复由 DeepSeek Harness 完成，未自行宣称独立验收通过。Phase 2 未启动。

## 复审入口

按顺序阅读：

1. `docs/audit/ASTRA_PHASE_1_AUDIT.md` — 原审计（未改动）
2. `docs/audit/PHASE_1_FIX_REPORT.md` — F01–F12 逐项状态、根因、修复位置
3. `docs/audit/PHASE_1_REGRESSION_RESULTS.md` — 命令、注入点、A01–A14 观察、反证
4. `PHASE_1_REVIEW.md` — 更新后的阶段评审（G1/G4 状态）

## 重点修改文件

| 文件 | 关注点 |
|---|---|
| `services/vault_core.py` | `atomic_write` / `_windows_exclusive_lock` / `preserve_conflict`（F01）；`_write_proposal` / `verify_proposal_identity`（F02）；`revoke` / `apply_receipt` / `_recover`（F03/F09）；`is_reparse_point` / `has_reparse_ancestor` / `Vault.__init__` / `read_bytes`（F04）；`register` / `_index_by_id` / `parse_meta`（F05/F06）；`plain_text` / `review_markdown`（F07） |
| `services/remote_gate.py` | `RemoteGate.build` / `looks_like_path`（F08）；`CONTRACT` / `ask_remote` / `merge_remote`（F10） |
| `tools/lab.py` | `register`、`validate` |
| `tests/test_lab.py` | 新增 28 项 `test_F01_*` … `test_F12_*` |

## 可直接执行的复验命令

```powershell
$env:PYTHONUTF8='1'
python -m unittest discover -s tests -v          # 期望 90 OK
python tools/lab.py validate                      # 真实统计，不再固定数字
python sandbox/verify_lab_delivery.py            # ZIP + 语义一致性
python sandbox/verify_research.py                # Phase 0 基线 partial（非 Phase 1 质量）
python docs/audit/astra_boundary_tests.py        # exit 0 = 执行完成，非通过
git diff --check -- . ':(exclude)G02_AI_KNOWLEDGE_DISCOVERY.md'
```

单项复验：

```powershell
python -m unittest tests.test_lab -k F01     # 并发
python -m unittest tests.test_lab -k F02     # 提议身份
python -m unittest tests.test_lab -k F03 -k F09
python -m unittest tests.test_lab -k F04     # 隔离（含真实 Junction）
python -m unittest tests.test_lab -k F05 -k F06
python -m unittest tests.test_lab -k F07 -k F08 -k F10
```

## 需要重点挑战的假设

1. **F01 残余窗口**：`pre = path.read_bytes()` 到 `LockFileEx` 之间。我声称「锁前检测覆盖绝大多数」，未在真实编辑器多进程压测下量化。请用真实 Obsidian 同时保存验证。
2. **F01 原地写放弃 rename 原子性**：崩溃时文件可能半写，依赖回执重放恢复。请注入锁内崩溃验证。
3. **F02 内容哈希覆盖范围**：`content_hash` 含 response、vocab_digest、candidate_revisions、model_id、remote_status、remote_error。若审计认为 `generated_at` 或其他字段也应绑定，请指出。
4. **F04 允许根路径**：默认仅工程根。测试用临时目录显式传入 `allowed_roots`。请验证工程外同名目录确实被拒。
5. **F06 YAML 子集边界**：锚点/别名被拒；块标量 `|`/`>` 保留为纯文本；多文档 `---` 不支持。请用 Obsidian Properties 实际序列化挑战。
6. **F08 路径检测**：正则黑名单。请构造未覆盖的路径形态（如 `~/x`、`%USERPROFILE%`）。
7. **F10 契约**：要求恰好六字段。若模型返回 `topic_suggestions` 会被拒。这是有意设计。
8. **F11 折中**：「待审核」与「未处理」视图当前都筛 `pending`。请判断是否可接受。
9. **A08/A10 探针反证**：见回归结果 §4。请确认反证测试是否充分。

## 残余问题

- 掉电耐久未验证（无 fsync）
- GUI 未走查
- 远程分类未真实调用
- Phase 1 质量指标（留出 2.5%）未达执行书门槛——非本轮审计范围，但阻止 Phase 1 验收

## P0/P1 是否全部关闭

| 级别 | 项 | 关闭依据 |
|---|---|---|
| P0 | F01 | 跨进程锁 + 真实子进程测试；探针反证见回归结果 §4 |
| P0 | F02 | 内容哈希 + 审批重算；4 项回归 |
| P1 | F03 | 事件式撤销 + 崩溃对账 + 人工编辑保护 |
| P1 | F04 | 双重授权 + reparse 全路径；9 项回归含真实 Junction |
| P1 | F05 | register 幂等；交付库真实走通 |
| P1 | F06 | 标准 YAML + ID 索引；改名/移动/重复/大小写 |
| P1 | F07 | plain_text；审查页实测 |
| P1 | F08 | 同一 provenance + 全路径检测 + 零请求验证 |
| P1 | F10 | 契约入 prompt + 10 类非法输出降级 |

**开发方判定：P0/P1 全部关闭，P2 F09/F11/F12 关闭。** 最终以 Astra 复审为准。
