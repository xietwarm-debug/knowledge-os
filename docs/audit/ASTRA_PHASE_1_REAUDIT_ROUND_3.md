# Astra Phase 1 第三轮独立复审

日期 2026-11-28，基线 9d57445。结论为 **仍不通过，保持 Phase 2 未启动**。新增预写日志解决了简单半写恢复，但恢复流程尚未满足原文保护、陈旧审批拒绝和幂等要求。

本轮仅新增报告与独立测试文件，未改业务源码，未使用私人数据、真实模型 API、子代理或 GUI。审计开始 Git 工作区干净。

## 已复验成果

- 完整 unittest 实跑 103 项，13.427 秒，OK。
- validate 返回 10 候选、13 Inbox、4 applied 回执、0 未完成日志。
- 交付恢复验证 86 文件，ZIP 哈希和当前语义检查通过。
- Phase 0 验证仍 partial，领域和链接各 24/26。
- A01–A14、B01–B06 两轮探针均已复跑。B01 普通笔记共存、B02 改名后路径链接、B04 类型错误受控降级、B05 词表变化拒绝均得到预期改善。B06 简单半写可以恢复。
- R3、R6 的限定修复可以接受。R4 路径链接生成改善，但 relink 引入新的后续编辑保护缺口。R1/R2/R5 的恢复闭环仍不能关闭。

未执行交接中的原库 relink 或 demo_e2e，以免审计变成对交付内容的修改。全部新异常测试只运行于自动清理的临时合成副本。

## 新复现的阻断与严重问题

### C01 · P0 · 恢复把合法新编辑当成半写覆盖

位置 services/vault_core.py:975 recover_journals，else 分支。

复现步骤为先生成建议，在日志落盘后、笔记写入前注入异常，然后模拟用户在原始笔记末尾增加 NEW USER EDIT，再调用 recover。

实测 edit_preserved=false，recovered_from_journal=1。恢复直接用 original 字节覆盖当前文件，没有保留新编辑版本。仅因当前 SHA 既不等于 original 又不等于 new，不能判断它是损坏文件；合法编辑也满足该条件。

要求未知第三版本默认进入冲突，完整保留当前、原始和拟写三个版本。禁止自动覆盖未知内容。修复测试须验证正常新编辑、半写、删除后重建、同步冲突等情况均无静默数据丢失。不能仅增加备份后仍把冲突误报成功。

### C02 · P1 · 日志恢复绕过候选与词表再验证

位置 services/vault_core.py:975，original_sha 分支。

复现为日志落盘后阻断笔记写入，删除本次候选并修改磁盘词表标签，随后 recover。

实测 journals_reapplied=1、笔记 approved，related 仍指向已删除候选。apply_receipt 中新增的 check_vocab 与候选检查被 recover_journals 直接写 new 字节的路径绕过。

要求区分已经实际生效后的记账与尚未生效的重放。后者必须重新验证原文、身份、隐私、词表摘要、候选存在性和版本及当前事件状态。测试应明确断言已失效目标不发布、笔记不变为 approved，而非仅断言返回包含某个键。

### C03 · P1 · 归档日志被重复当作活动事务执行

位置 services/vault_core.py:975，glob('*.json') 与 .recovered-*.json 留档规则。

复现为日志落盘后模拟半写，第一次 recover 恢复原始文件并将事件标 stale。第二次 recover 又扫描归档日志，以 original_sha 匹配重放旧 new 内容。

实测第二次 journals_reapplied=1，笔记变为 approved。这违反恢复幂等，并重新激活已经失效的决定。

要求活动事务和历史归档使用独立目录或明确可校验的状态。恢复必须检查对应回执状态，禁止 stale/撤销/已终结事务重新应用。测试连续恢复三次，逐文件比较笔记、回执、活动日志和归档状态。

### C04 · P1 · relink 重置审批版本基线，使撤销覆盖后续人工分类

位置 services/vault_core.py:811 relink。

复现为批准笔记后，用户将 domains 改成 D01；随后候选改名，运行 relink，再 revoke。

实测撤销成功，domains 变回 []。relink 更新 applied_revision 时把用户随后编辑也纳入“审批写入的版本”，削弱了原来的人工编辑保护。

要求 relink 在独立派生操作中只修改经授权链接，保留原审批基线和后续用户编辑来源。撤销应只撤销该审批产生的差异，发生交叉编辑则提示冲突。补“人工分类编辑＋候选改名＋relink＋撤销”的端到端断言。

## 静态审查补充

recover_journals 的 note_path 直接由 self.root / journal['note_relpath'] 构造，读取与写入没有经过统一 path/read_bytes 边界。新的恢复入口应补绝对路径、父目录逃逸、符号链接/Junction、日志字段和回执身份绑定检查。此项本轮仅作代码风险记录，未对真实库外目标执行攻击。

恢复日志未验证完整事务约束，仅字节哈希自洽不能证明内容可执行。日志属于待验证持久输入，需检验 schema、receipt_id、note_id、目标路径、事件状态及字节摘要之间的一致性。

## 回归证据质量

tests/test_audit_round2.py 的 test_R5_changed_vocab_also_blocks_recovery 只断言返回含 recovered_from_journal 键，没有断言是否阻止陈旧发布。其结果即使为 0，也满足测试。C02 正是此遗漏。

test_R2_revoke_every_boundary_reconciles 允许 pending 或 approved，缺少每个注入点应达到的明确状态，以及回执与笔记一致性的充分断言。应先定义各边界状态表，再按表测试。

现有测试证明简单正常路径和部分中断可工作，但不能支撑“恢复全边界已关闭”。F11、GUI、真实模型质量、鸿蒙、独立介质与掉电耐久仍保留之前的未完成状态。

## 可直接交付开发方的任务

1. 优先修 C01，任何无法证明来源的当前字节一律保留，进入冲突。
2. 修 C02/C03，统一事务重放门禁和终结状态，归档不可再执行。
3. 修 C04，禁止 relink 重置用户编辑保护基线。
4. 给恢复入口补路径、身份及日志 schema 校验。
5. 把四个探针转换为有明确预期状态的失败回归。加强 R2/R5 现有弱断言。
6. 重跑完整测试及历轮探针，提交每次恢复前后笔记/回执/日志哈希和状态。
7. 更新修复报告为“待独立复审”，暂不进入 Phase 2。

独立复现脚本为 docs/audit/astra_round3_tests.py，命令 python docs/audit/astra_round3_tests.py。C01–C04 均已实际执行，退出 0 仅代表探针执行完毕。此轮未修改原审计和原探针。
