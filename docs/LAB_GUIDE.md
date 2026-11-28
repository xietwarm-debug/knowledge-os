# Phase 1 实验库使用指南

日期：2026-11-28。对应实现：`services/vault_core.py`、`services/remote_gate.py`、`tools/lab.py`。

## 打开实验库

在 Obsidian 选择「打开其他库 → 打开本地仓库」，指向 `Knowledge-OS-Codex/Knowledge-OS-Lab`。**不要**选择已有正式库。若出现安全提示，仅对实验库继续；保持 Restricted Mode。

实验库必须位于工程目录内且带有效 `System/EXPERIMENT.json` 标记；其他位置的同名目录、软链接或 Junction 指向的目录都会被工具拒绝。

## 录入（三种方式）

**A. 命令行捕获**（工程根目录）

```powershell
python tools/lab.py capture --text "你的原话" --privacy synthetic
```

**B. 在 Obsidian 里直接写**（原生录入）

在 `Inbox/` 新建笔记，选 `System/Templates/` 下的模板（灵感 / 小知识 / 提问 / 概念 / 来源 / 研究），只写正文。模板不含 id、不自动填时间。保存后：

```powershell
python tools/lab.py register Inbox/<文件名>.md --privacy synthetic
```

工具会生成 UUID、填入 UTC 创建时间，**保留你的文件名和正文原字节**。重跑幂等。 Obsidian Properties 写出的标准 YAML（裸标量、引号、内联/块列表）都能读；未知属性（如 `tags`）保留不丢。改名、移动文件都不影响定位——身份是文内 UUID，不是文件名。

**C. 默认 private**：自由输入不加 `--privacy synthetic` 即为 private，永远只走本地规则，不出站。

录入时**不选分类、不填标签、不手输 UUID**。

## 生成建议

```powershell
python tools/lab.py propose <UUID>              # 本地规则，零出站
python tools/lab.py propose <UUID> --send       # 仅 synthetic，经网关由模型在候选内选择
```

`--send` 的门禁检查**整个 payload**：当前记录和每一个候选都必须 privacy 和 source_kind 都是 synthetic；路径（Windows 盘符正反斜杠、UNC、POSIX、file URI）不出站；词表随请求发送但固定到审核版本。任何一项不满足就不发请求。模型输出必须严格符合契约（恰好六个字段），否则整份回答被拒、保留本地结果并记录原因。

打开 `Reviews/<UUID>.md` 阅读：标题、类型、领域、主题、候选链接与理由。所有模型字段以**纯文本**呈现——链接、图片、HTML、嵌入都会被中和，不会触发任何外发或执行。页面顶部写明**提议 ID**。

## 审核

```powershell
python tools/lab.py review <UUID> --proposal <提议ID> --yes            # 全部批准
python tools/lab.py review <UUID> --proposal <提议ID> --accept <候选UUID> --yes   # 只接受部分
python tools/lab.py review <UUID> --proposal <提议ID> --reject-links "语义不匹配" --yes
python tools/lab.py defer <UUID> --proposal <提议ID>      # 稍后
python tools/lab.py reopen <UUID>                          # 重开
python tools/lab.py revoke <UUID> --reason "误批准" --yes  # 撤销已批准的
python tools/lab.py recover                                # 逐条重放未应用回执
python tools/lab.py relink                                 # 目标改名/移动后重建链接
```

- `--proposal` 把批准绑定到你实际读过的那份提议。提议 ID 由内容哈希决定：建议、模型输出、词表内容或候选任一变化都会生成新 ID，旧 ID 批准会被拒绝（词表同版本号但内容变化也会被拒绝）。
- 撤销是追加事件，不改写原回执。若审批后笔记被人工编辑过，撤销会拒绝。
- `recover` 先处理**事务日志**再处理回执：即使笔记被半写或截断到 0 字节，也会用日志里的原始字节还原（不依赖损坏文件可解析）。
- `relink` 从回执中不可变的 `target_id` 重建 `related` 链接，使用目标**当前**的 Vault 路径，因此改名/移动后链接不会悬空。

## 待注册队列

`Inbox/` 里没有 frontmatter、空文件、或模板原样文件不会被当成知识记录，也不会阻断其他笔记。它们进入待注册队列：

```powershell
python tools/lab.py validate         # pending_registrations 列出待注册文件
python tools/lab.py register Inbox/<文件名>.md --privacy synthetic
```

## 并发与编辑器

批准时工具对源文件持有 OS 级排他锁（跨进程有效）：在检查到写入的窗口内，Obsidian 的保存会**失败**而不是静默覆盖。锁前已发生的编辑会被检测、保留三版（editor / approval / expected）到 `<文件名>.conflict/` 并报冲突。

**保证边界**：写入采用「预写日志 → 锁内写入 → 记账 → 删日志」。进程中断（半写、截断、写后异常）可由日志还原原始字节；**掉电耐久未验证**（仅 flush，无 fsync，日志与笔记同卷）。

## 导航

- **世界地图**：12 个多归属入口，同一笔记可从多个领域进入。
- **灵感宇宙**：同一 `.base` 含五个视图（时间流 / 未处理 / 待审核 / 已批准 / 分类浏览）。提议生成后笔记仍为 `pending`，批准后才变 `approved`——「待审核」视图筛 `pending`。
- **第二大脑 / 研究院 / 学习中心 / 项目 / 生活**：轻量导航。
- **数字图书馆**：两张合成来源卡（虚拟 PDF 页码、虚拟课程时间戳），原件**本机不存在**。

## 手机

**未实测。** 鸿蒙机型、系统版本、客户端可用性均未知。兜底：离线 Markdown 编辑器，每条一个 UTF-8 文件，经用户控制的本地交接给桌面，`register` 后按 UUID 去重。自动同步**未通过**。

## 校验与恢复

```powershell
python tools/lab.py validate              # 真实统计：索引数、未注册数、回执按状态计数、检查范围
python sandbox/verify_lab_delivery.py     # ZIP 隔离恢复 + ID/词表/链接/回执语义一致性
```

`recover` 不是灾难备份。restic / 独立介质 / 异地备份未启用。

## 已知限制

- 审核在命令行，无客户端内一键按钮。
- 本地规则覆盖面窄（见测试报告），真实内容依赖远程模型。
- GUI 中 Bases 与双链显示未走查。
- 模板不自动生成 UUID，需 `register`。
