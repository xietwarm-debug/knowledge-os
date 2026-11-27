# 本机环境与证据边界

2026-11-27，Windows 桌面本地工程。下列结果来自本次进程，启动工程的 Linux 验证另见 [启动包记录](STARTER_VERIFICATION.md)。

| 检查 | 本机观察 | 用途或限制 |
|---|---|---|
| 工程完整性 | ZIP 32 项 CRC 校验成功，逐文件字节比较 32/32 相同 | 在工程改动前完成；原 ZIP 保留 |
| 基础工具 | Python 3.12.14，Git 2.55.0.windows.5，Node v25.2.1 | Python 标准库可独立运行；未安装依赖 |
| Obsidian | 可执行文件产品版本 1.13.7.0，CLI 入口在 PATH | 未调用任何面向活动库的 CLI 命令，未核实已加载的应用内部版本 |
| 硬件 | WMI 报告 50,958,012,416 B 物理内存，NVIDIA GeForce RTX 5070 Ti | 未测显存、驱动兼容和模型推理吞吐 |
| 本地磁盘 | 逻辑卷 C/D/E/F/G/H 可用空间分别约 222/294/395/1518/3371/211 GiB | 仅卷级容量查询；卷和物理 SSD/HDD 的对应关系未核实 |
| 手机 | 用户确认鸿蒙 OS | 机型、系统大版本、APK 运行条件和 Obsidian 实机版本待核实 |
| 工程工具 | 已接管为 DeepSeek Harness 主控；三个独立只读复核子代理及公共/合成反代任务实际运行 | 反代模型为无文件访问权文本顾问，工具探测不执行工具 |
| 网关基础 | 真实鉴权发现 20 个 ID；六目标模型严格 JSON 和工具调用协议均通过 | 协议通过不是任务质量或本地推理；模型级结果以 [R12](research/R12-model-eval.md) 为准 |
| Git | 新建本地 main，启动包基线 c12be07；已核查密钥、原始返回和资产统计忽略规则 | 未设置远端 |

复核命令为 `python -m tools.preflight`、`python -m unittest discover -s tests -v` 和 `git diff --check`。系统信息取自 Win32_ComputerSystem、Win32_VideoController、Win32_LogicalDisk 及 Obsidian.exe 文件元数据。预检没有枚举文件系统中的旧库。
