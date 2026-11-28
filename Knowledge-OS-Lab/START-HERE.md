# Knowledge OS · 独立实验库

> [!important] 合成实验环境
> 此库不包含真实私人知识，不是正式知识库。零社区插件，所有核心内容都是普通 Markdown。可以立即浏览、搜索和新建灵感；命令行审批是桌面辅助流程。

## 十个入口

| 入口 | 用途 |
|---|---|
| [[Dashboards/灵感宇宙\|灵感宇宙]] | 时间流、未处理、待审核、已批准、分类浏览 |
| [[Dashboards/审核中心\|待审核]] | 审核队列与逐条操作说明 |
| [[World/世界地图\|世界地图]] | 十二个多归属领域 |
| [[Dashboards/数字图书馆\|图书馆]] | 两张合成来源卡，原件在库外 |
| [[Dashboards/第二大脑\|第二大脑]] | 概念卡与个人理解 |
| [[Dashboards/研究院\|研究]] | 研究课题导航 |
| [[Dashboards/学习中心\|学习]] | 待解答问题 |
| [[Dashboards/项目\|项目]] | 轻量导航 |
| [[Dashboards/生活\|生活]] | 轻量导航 |

**记录灵感 / 小知识 / 提问**：在 `Inbox/` 新建笔记，选择 `System/Templates/` 下的对应模板（灵感 / 小知识 / 提问 / 概念 / 来源），只写正文。id 由桌面工具赋值。

## 五分钟体验

1. 打开 [[Dashboards/灵感宇宙|灵感宇宙]]，切换五个视图，看 12 条跨领域演示记录。
2. 打开 [[Dashboards/审核中心|审核中心]]，对一条记录运行下方命令，阅读 `Reviews/` 里生成的建议页。
3. 批准后回到世界地图，从两个不同领域点进同一条记录。

## 桌面命令

在工程根目录执行（`Knowledge-OS-Lab` 必须保持此名称，且位于工程目录内）：

```powershell
python tools/lab.py validate
python tools/lab.py capture --text "为什么一家店盈利却没钱发工资？" --privacy synthetic
python tools/lab.py propose <UUID>              # 本地规则，零出站
python tools/lab.py propose <UUID> --send       # 仅 synthetic，经网关由模型在候选内选择
python tools/lab.py review <UUID> --proposal <提议ID> --yes
```

## 原生录入（在 Obsidian 里直接写）

在 `Inbox/` 新建笔记，选 `System/Templates/` 下的模板，只写正文。模板不含 id，也不自动填时间。保存后：

```powershell
python tools/lab.py register Inbox/<文件名>.md --privacy synthetic   # 生成 UUID、填 UTC 时间、保留文件名和正文字节；重跑幂等
```

`--send` 的门禁检查**整个 payload**：当前记录和每一个候选都必须 privacy 和 source_kind 都是 synthetic，文件名/路径不出站，任何一项不满足就不发请求。自由输入默认 private，永远只走本地。

## 审核、稍后与撤销

```powershell
python tools/lab.py review <UUID> --proposal <提议ID> --accept <候选UUID> --yes   # 只接受部分
python tools/lab.py review <UUID> --proposal <提议ID> --reject-links "语义不匹配" --yes
python tools/lab.py defer <UUID> --proposal <提议ID>      # 稍后
python tools/lab.py reopen <UUID>                          # 重开（内容不变则提议 ID 不变）
python tools/lab.py revoke <UUID> --reason "误批准" --yes  # 撤销已批准的，原文不变；若审批后笔记被改过则拒绝
python tools/lab.py recover                                 # 先重放事务日志，再重放未应用回执；损坏项隔离、健康项继续
python tools/lab.py relink                                  # 候选改名/移动后，按回执中的目标 ID 重建链接
```

没有任何 frontmatter、空文件或模板原样文件不会被当成知识记录，也不会阻断其他笔记；它们进入待注册队列（`validate` 的 `pending_registrations`），用 `register` 出队。

提议 ID 由内容哈希决定：建议、模型输出、词表或候选任一变化都会生成新 ID，旧 ID 批准会被拒绝。

## 边界

没有自动同步、付费、备份到网盘或生产迁移。手机端未做鸿蒙真机测试。GUI 中的 Bases 视图与双链显示尚未在真实客户端走查。
