# Phase 1 审计缺陷修复报告

修复日期：2026-11-28。起止提交：`7ca27a5` → 本次提交（见 Git 日志）。依据：`docs/audit/ASTRA_PHASE_1_AUDIT.md`（基线 `7ca27a5`，原样保留）。

## 修改范围

| 文件 | 改动 |
|---|---|
| `services/vault_core.py` | F01 跨进程锁 + 冲突保留；F02 内容哈希提议 ID；F03 撤销事件化；F04 实例身份 + reparse 边界；F05 register；F06 标准 YAML + ID 索引；F07 plain_text；F09 逐项隔离；F11 视图；F12 validate |
| `services/remote_gate.py` | F08 全字段门禁 + 路径检测；F10 契约入 prompt + 严格校验 |
| `services/lab_content.py` | 研究模板、日期占位修正、Bases 视图、START-HERE |
| `tools/lab.py` | `register` 子命令；`validate` 真实统计 |
| `sandbox/verify_lab_delivery.py` | F12 语义一致性 |
| `tests/test_lab.py` | 新增 28 项审计回归 |
| `docs/LAB_GUIDE.md` | 全面更新 |
| `Knowledge-OS-Lab/`、`vault-lab-template/` | 重建/同步 |

审计原文 `docs/audit/ASTRA_PHASE_1_AUDIT.md` 与探针 `docs/audit/astra_boundary_tests.py` 未改动。

## F01–F12 逐项状态

| ID | 级别 | 状态 | 根因 | 最小修复 | 位置 |
|---|---|---|---|---|---|
| F01 | P0 | **已关闭** | `atomic_write` 两次检查与 rename 之间有窗口；文件锁只约束同锁程序，编辑器不参与 | 检查→写入全程持有 Windows `LockFileEx` 跨进程排他锁，锁内原地写（rename 无法跨锁）；锁前编辑检测并保留三版到 `.conflict/`；锁后空文件恢复 | `vault_core.py` `_windows_exclusive_lock`、`atomic_write`、`preserve_conflict` |
| F02 | P0 | **已关闭** | 提议 ID 仅由源版本/候选/模型决定，未覆盖 response 与词表内容 | 提议 ID = `uuid5(content_hash)`，内容哈希覆盖 response、词表摘要、候选、模型、远程状态；审批时重算并校验 | `_write_proposal`、`verify_proposal_identity`、`vocab_digest` |
| F03 | P1 | **已关闭** | 撤销回执先记 applied 再写笔记；改写原回执；不检查审批后编辑 | 撤销为独立 pending 事件经 `apply_receipt` 统一应用；应用后才标 applied 并记 `applied_revision`；原回执不改写；撤销前校验笔记仍等于审批版本 | `revoke`、`apply_receipt` revoke 分支 |
| F04 | P1 | **已关闭** | 目录名是唯一授权；resolve 后 symlink 不可见；taxonomy 绕过安全路径 | 允许根路径 + EXPERIMENT.json 双重授权；`lstat` 逐级检查 reparse（symlink/Junction/云占位）；taxonomy 经 `safe_read`；`read_bytes`/`path`/`candidates` 统一边界 | `is_reparse_point`、`has_reparse_ancestor`、`Vault.__init__`、`path`、`read_bytes` |
| F05 | P1 | **已关闭** | 无普通 Markdown 注册入口；模板缺 id；日期占位伪装 UTC | `register(relative)` 一次赋 UUID、填 UTC、保留文件名与正文字节、幂等；模板去掉时间占位并说明；补 research 模板 | `Vault.register`、`lab.py register`、`lab_content.TEMPLATES` |
| F06 | P1 | **已关闭** | 只接受 JSON 兼容 YAML；按文件名定位 | 标准 YAML 子集（裸标量、引号、内联/块列表、BOM、CRLF）；未知属性保留；按文内 UUID 建索引；重复 ID 与大小写冲突检测 | `parse_meta`、`yaml_scalar`、`_index_by_id`、`register_filename` |
| F07 | P1 | **已关闭** | 模型字段原样插入审查 Markdown | `plain_text()` 中和链接/图片/HTML/wikilink/换行；候选链接目标经 UUID 校验、alias 转义 | `plain_text`、`review_markdown` |
| F08 | P1 | **已关闭** | 当前笔记不查 source_kind；路径黑名单不全；词表无版本 | 笔记与候选用同一 `_provenance_ok`（privacy + source_kind）；路径检测覆盖盘符正反斜杠/UNC/POSIX/file URI；payload 整体复查；词表带版本 | `remote_gate.RemoteGate.build`、`looks_like_path` |
| F09 | P2 | **已关闭** | 损坏 JSON 在隔离块外；提议用 write_text | `_recover` 逐回执隔离 JSON/缺失/异常；健康项继续；提议与审查页改 `atomic_write` | `_recover`、`_write_proposal` |
| F10 | P1 | **已关闭** | SYSTEM 契约未发送；顶层类型/字段不校验；虚构链接静默过滤 | 契约文本进入实际 prompt；先校验顶层类型、恰好字段、枚举、长度、候选成员、重复；任何违规整份拒绝并记原因 | `remote_gate.CONTRACT`、`ask_remote`、`merge_remote` |
| F11 | P2 | **已关闭** | 待审核视图筛 `review`，但提议后笔记仍 `pending` | 视图改为筛 `pending`；不改笔记元数据（避免提议陈旧） | `lab_content` Bases |
| F12 | P2 | **已关闭** | validate 固定数字；恢复只比字节；指南陈旧 | validate 返回真实统计与检查范围；恢复校验加 ID/词表/链接/回执语义；指南重写 | `lab.py validate`、`verify_lab_delivery.semantic_checks` |

## 修复前失败 → 修复后通过

每项的失败机制与证据见 [PHASE_1_REGRESSION_RESULTS](PHASE_1_REGRESSION_RESULTS.md) §A01–A14。要点：

- A08 编辑竞态：探针仍输出 `approval content`，**因为探针 patch 的是 `Path.replace`，而修复后不再使用 rename**（改为锁内原地写），注入点未被触发。反证：`test_F01_editor_save_in_final_window_is_refused_not_lost` 用**真实子进程**在锁内尝试写入，被 Windows 拒绝（`PermissionError`），源字节完整。
- A10 撤销崩溃：探针让**所有** `atomic_write` 抛错，撤销回执未落盘（事件未发生 = 正确）。反证：`test_F03_revoke_crash_after_receipt_is_reconciled_by_recover` 让回执落盘后再崩溃，`recover` 正确重放。

## 未解决问题与风险

1. **掉电耐久未验证**：仅 `flush()`，无 `fsync`。进程崩溃可由回执重放恢复；断电可能丢最近写入。
2. **F01 残余窗口**：`pre` 读取到锁获取之间（微秒级）理论上仍有窗口；已通过锁前检测覆盖绝大多数情况，未在真实编辑器多进程压测下量化。
3. **GUI 未走查**：Bases 视图、双链解析、Properties 实际序列化未在真实客户端验证。
4. **远程分类未真实验证**：门禁与契约经 mock 验证；真实 API 需密钥。
5. **F11 折中**：「待审核」与「未处理」视图当前都筛 `pending`，因 Bases 无法查询 Reviews 文件存在。提案状态以 `Reviews/` 为权威。
6. **质量指标未达执行书门槛**（留出 2.5%），非本轮审计范围，仍为 Phase 1 未通过项。
