# Knowledge OS · 独立实验库

> [!important] 合成实验环境
> 此库不包含真实私人知识，不是正式知识库。零社区插件，所有核心内容都是普通 Markdown。可以立即浏览、搜索和新建灵感；命令行审批是桌面辅助流程。

## 先体验这五个入口

1. [[Dashboards/灵感宇宙|灵感宇宙]]：三条待审合成灵感。
2. [[Dashboards/审核中心|审核中心]]：查看待审队列。
3. [[World/世界地图|世界地图]]：十二个多归属领域。
4. [[Dashboards/数字图书馆|数字图书馆]]：来源卡与库外原件的逻辑分工。
5. 在 `Notes/` 打开“现金流”“能源经济学”“冷链物流”等概念卡，体验别名和消歧。

## 在桌面实际运行

在工程根目录执行（`Knowledge-OS-Lab` 必须保持此名称）：

```powershell
python tools/lab.py validate
python tools/lab.py capture --text "为什么一家店盈利却没钱发工资？" --privacy synthetic
python tools/lab.py propose <新记录的UUID>
python tools/lab.py review <UUID> --yes
```

审核前在 `Reviews/` 打开对应的 Markdown 建议页，页面写明本页的提议 ID。批准时必须用 `--proposal` 回传你读过的那个 ID，防止中途重新提议后批准了没看过的内容：

```powershell
python tools/lab.py review <UUID> --proposal <提议ID> --yes
```

只接受部分链接：追加 `--accept <候选UUID>`；拒绝所有链接：追加 `--reject-links "语义不匹配"`。原文始终不变，批准后回到世界地图或 Backlinks 查看关系。`recover` 只重放尚未应用的回执，失效的回执会被标记为 stale 而不写入。

## 隐私与边界

自由输入默认 private，仅本地规则处理，远程 AI 不接受此库的任意内容。没有自动同步、付费、备份到网盘或生产迁移。手机端可在用户自行选择的路径打开此库，但当前未做鸿蒙真机测试。
