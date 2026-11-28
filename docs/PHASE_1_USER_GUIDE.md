# Phase 1 用户指南

## 打开实验库

在 Obsidian 选择「打开其他库 → 打开本地仓库」，指向 `Knowledge-OS-Codex/Knowledge-OS-Lab`。**不要**选择已有正式库。若出现安全提示，仅对实验库继续；保持 Restricted Mode，不安装社区插件。

打开后从 `START-HERE.md` 开始，侧边栏 Bookmarks 已固定 5 个入口。

## 桌面：录入

**方式一（推荐给批量）：** 工程根目录 PowerShell

```powershell
python tools/lab.py capture --text "你的原话" --privacy synthetic
```

返回 `note_id`。自由输入请用默认 `--privacy private`，它永远只走本地规则。

**方式二（在 Obsidian 内）：** 在 `Inbox/` 新建笔记，选 `System/Templates/` 下对应模板（灵感 / 小知识 / 提问 / 概念 / 来源），只写正文。**注意**：模板不含 `id`，需用 `capture` 重新导入，或在桌面工具中赋 ID。原生模板不能自动生成 UUID，这是已知限制。

录入时**不选分类、不填标签、不手输 UUID**。

## 桌面：生成建议

```powershell
python tools/lab.py propose <UUID>              # 本地规则，零出站
python tools/lab.py propose <UUID> --send       # 仅 synthetic，经网关由模型在候选内选择
```

`--send` 的门禁检查**整个 payload**：当前记录和每一个候选都必须是 synthetic，文件名与路径不出站，任何一项不满足就不发请求。

打开 `Reviews/<UUID>.md` 阅读建议：标题、类型、领域、主题、候选链接与理由，页面顶部写明本页的**提议 ID**。

## 桌面：审核

```powershell
# 全部批准（必须回传你读过的提议 ID）
python tools/lab.py review <UUID> --proposal <提议ID> --yes

# 只接受部分链接
python tools/lab.py review <UUID> --proposal <提议ID> --accept <候选UUID> --yes

# 拒绝全部链接，但保留分类
python tools/lab.py review <UUID> --proposal <提议ID> --reject-links "语义不匹配" --yes

# 稍后
python tools/lab.py defer <UUID> --proposal <提议ID>
python tools/lab.py reopen <UUID>            # 重开会生成新的提议 ID，需重读

# 撤销已批准的（原文不变，生成新回执引用原回执）
python tools/lab.py revoke <UUID> --reason "误批准" --yes

# 重放未应用的回执
python tools/lab.py recover
```

`--proposal` 把批准绑定到你实际读过的那份提议。若期间重新生成了提议，批准会被拒绝并要求重读。

批准后只改 frontmatter 的派生字段，正文逐字节不变。在世界地图或 Backlinks 回看关系。

## 导航

- **世界地图**：12 个领域是多归属入口，同一笔记可从多个领域进入，正文只有一份。
- **灵感宇宙**：同一 `.base` 含五个视图（时间流 / 未处理 / 待审核 / 已批准 / 分类浏览），点击视图名切换。
- **第二大脑 / 研究院 / 学习中心 / 项目 / 生活**：轻量导航，当前多为空视图，不扩展业务。
- **数字图书馆**：两张合成来源卡（虚拟 PDF 页码、虚拟课程时间戳），原件在库外且**本机不存在**，卡片摘录可离线阅读。

## 手机

**未实测。** 鸿蒙机型、系统版本、客户端可用性均未知。执行书允许的兜底：用任意支持离线保存的 Markdown 编辑器，每条记录一个 UTF-8 文件，经用户控制的本地交接交给桌面，按稳定 ID 去重。自动同步 **未通过**，不宣称可用。

## 恢复

`recover` 只在同一实验库内重放未应用的回执，**不是灾难备份**。交付包可解压到新目录恢复，逐文件哈希一致已验证；restic / 独立介质 / 异地备份均未启用。

## 已知限制

- 审核在命令行，没有客户端内一键审批按钮。
- 远程分类要求记录为 `synthetic`；自由输入不会出站，也得不到模型建议。
- 本地规则覆盖面窄（见测试报告），真实内容主要依赖远程模型。
- 模板不能自动生成 UUID。
- 撤销后需重新 `propose`，旧提议不复活。
