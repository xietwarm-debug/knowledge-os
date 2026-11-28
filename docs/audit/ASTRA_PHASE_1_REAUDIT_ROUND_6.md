# Astra Phase 1 第六轮独立复审

日期：2026-11-28。基线 HEAD f9d926b，业务修复 89c4505，对照上一轮 a8079bf。

## 独立结论

E01 **部分关闭，不能整体关闭**。普通恢复中的截断副本误认完整已修复；人工裁决竞争路径中，最新版本副本失败后没有可重试的工作项，仍有一项 P1（E01-R）。本轮未发现新的直接覆盖 P0 证据，不要求推翻已验证修复。Phase 1 不予整体通过，Phase 2 不启动。

本轮只新增本报告及独立探针；未修改业务源码、正式知识库或交付实验库，未读取私人资料、调用真实模型 API、安装插件、使用子代理。GUI、手机与真实断电未测试。

## 已接受的修复

- services/vault_core.py:365：冲突副本先写 staging，校验长度和 SHA 后发布。
- :403、:412：既有副本按实际内容验证，损坏副本隔离后重建。
- :1238、:1319：两条入口在发布清单前检查已引用副本。
- 普通恢复保存 current 时，独立注入零字节及前三字节写入后抛异常：原笔记保留、活动日志保留，解除故障后连续三次恢复均能得到正确 current 副本。

旧 astra_round5_tests.py 注入最终哈希文件的 write_bytes；新版改为 staging 再 replace，旧注入不再触发。其通过不能独立证明修复。本轮新探针记录 injection_hits=1，确认真正触发新版故障点。

## E01-R / P1：人工裁决最新版本保全失败后无法重试

位置：services/vault_core.py:1256 的 resolve_conflict，重点是 current_sha 前置检查及捕获写竞争后调用 _observe_extra 的分支；:1307 的 _observe_extra；:1352 的 recover_journals 只枚举活动日志。测试缺口为 tests/test_audit_round5.py:186–207。

复现命令：`python docs/audit/astra_round6_tests.py`。全部使用模板复制的临时合成库，四种组合均实际运行。

1. 留下待恢复事务，用户写入第三版本，recover 正常生成完整冲突包并归档日志。
2. 调用 resolve_conflict(..., original)。在 expected 绑定写入前模拟编辑器保存最新版本，写入被正确拒绝。
3. 在 _observe_extra 保存最新版本的 staging 时，分别注入零字节/前三字节后抛 OSError。
4. 清除注入，连续 recover 三次，再尝试显式 resolve_conflict。

两种 latest 故障的实际观察相同：

| 观察 | 结果 |
|---|---|
| 故障注入次数 | 1 |
| 当前笔记原位置仍保留最新版本 | true |
| 失败后存在活动日志 | false |
| 三次恢复后清单包含最新版本摘要 | false |
| 再次人工裁决 | 拒绝：The note changed since the conflict was recorded; review it again and resolve the newer conflict. |

原因：原冲突已归档；_observe_extra 失败前没有建立新的待重试记录，恢复不会再访问该冲突。清单仍绑定旧 current_sha，人工重试也在前置检查处退出，不能补存最新版本。不是原文已被覆盖，而是最新版本未被保全且正常重试流程卡住；用户后续继续编辑时，该版本缺少承诺的独立副本。

开发测试注释声称“later retry can still preserve the newest version”，但只断言 damaged_roles(entry)==[]。该断言遍历清单中已经存在的条目；最新版本根本没有进入清单时也会通过。因此 157 项全绿不足以关闭此项。

## 独立验证结果

| 命令 | 实际结果 |
|---|---|
| python -m unittest discover -s tests -v | 157 项，OK；为获取未截断汇总再次执行，23.836 秒 |
| python tools/lab.py validate | passed；10 索引笔记、12 领域、8 主题、13 Inbox、4 applied、0 未完成日志 |
| python sandbox/verify_lab_delivery.py | 86 文件；ZIP 恢复 SHA 一致；现有语义检查通过；GUI/mobile 明确 false |
| python sandbox/verify_research.py | partial；领域和链接匹配各 24/26；278 次非法审批拒绝 |
| python docs/audit/astra_round6_tests.py | 四种故障组合执行完毕；普通恢复两种成功，latest 两种均复现 E01-R |
| git diff --check | 通过 |

探针打印观察值，退出 0 表示执行完毕，不代表所有业务要求通过。现有测试日志的预期拒绝消息不算测试失败。本轮未重跑全部历史独立探针；完整单测包含历轮回归，本结论限于本轮改动及上述实测范围。

## 可直接交给 DeepSeek 的最小修复任务

1. 保留现有 staging/hash/quarantine 修复及 D01/D02 保护；只修 E01-R 的重试生命周期。
2. 为已归档冲突的最新版本保存失败提供明确、持久、可发现的待办与恢复入口。可选择独立修复任务或明确的重新观察操作，不要盲目重启旧审批或执行归档事务。
3. 恢复或人工重新观察必须再次读取并校验当前内容，保存完整副本后才更新清单绑定；出现新编辑时保留当前版本并要求重新审核，不得自动选择 original/intended 覆盖原文。
4. 不能承诺恢复从未成功落盘且原位置已被后续编辑替换的旧字节。此时应明确报告该版本不可恢复，保留证据，禁止虚报补存完成。
5. 补充 latest 零字节、部分写入、清单写入失败、失败后重启/重新实例化、恢复前又有新编辑的回归。必须断言预期摘要实际存在于 observations、实际文件字节/长度/SHA 正确，以及重试入口能推进；不能只断言已有文件无损坏。
6. 连续恢复三次验证幂等，旧审批不重放，原笔记不被自动覆盖。更新修复报告和交接，逐项附命令、实际结果、提交范围与未验证项，交 Astra 复审。

## 阶段与产品门禁

F11 审核队列仍部分完成；GUI/Bases/Properties/双链、10 秒捕获与15 秒审核实际时长、鸿蒙、独立介质及掉电耐久仍未验收。本轮未重新测量分类质量；开发交接保留的留出集领域准确率 2.5% 未达执行书门槛，不能写成大模型实测通过。YAML 子集、路径竞争等既有边界未因本轮通过而关闭。

先完成上述小范围修复和复审，再按执行书处理产品验收。禁止以单测数量或本报告的局部认可宣布 Phase 1 全面通过，暂不进入 Phase 2。
