**Knowledge OS V0.2 桌面可用版**　Windows 双击 **`初始化个人知识库.pyw`**（或 `.bat`）一键创建并打开独立个人知识库；日常双击 **`打开知识工作台.pyw`**（或 **`启动知识工作台.bat`**）直达中文首页。完整说明见 [Knowledge OS V0.2 中文使用指南](docs/知识工作台使用指南.md) 与 [V0.2 交付评审报告](V0.2_RELEASE_REVIEW.md)。

# Knowledge OS · V0.2 桌面可用版

**V0.2 桌面可用版本已交付。** 包含独立个人知识库初始化、完整十二领域 × 五维分面世界知识地图、灵感宇宙捕获与审核修正闭环、统一知识管理、私人图书馆轻量资料闭环、学习/研究/项目工作台以及 SHA-256 本地安全备份与隔离恢复。需要 Obsidian 和 Python 3.10+，未配置 AI 模型时全部基础功能可离线完整使用。

## 1. Windows 快速开始（DeepSeek Harness）

1. 解压到新的工程目录，例如 `D:\Projects\Knowledge-OS-Harness`，不要解压进旧 Obsidian 库。打开 Harness 桌面客户端，用官方账户登录，选择此本地工程目录。确认在本机执行，不是远程云工作区；保留工作区写入及正常审批边界。
2. 在**你自己打开的本地 PowerShell** 中进入工程目录，执行下列命令。已在本地反代平台轮换 API Key 后再使用。不要在 Harness 消息、代码、命令参数中粘贴密钥。

```powershell
cd D:\Projects\Knowledge-OS-Harness
python -m tools.preflight
python -m unittest discover -s tests -v
python -m tools.gateway set-key
python -m tools.gateway discover
```

`set-key` 会隐藏输入，将密钥保存于被 Git 忽略的 `config/.proxy-key`（本地明文、继承操作系统权限）；更安全的替代是由你在实际执行进程中配置环境变量 `KNOWLEDGE_OS_API_KEY`。桌面客户端可能不会继承另一个 PowerShell 的临时环境变量；重启客户端或使用本地密钥文件。不要分享已经写入密钥的工程目录。若 `python` 命令不可用，尝试 `py -3`，并相应替换后续命令；Python 低于 3.10 时需要先更新。

3. 发现模型后复制配置模板，填入实际接口返回的 model ID（不要把模型显示名当 ID）。可以由 Harness 帮你匹配，但对模糊匹配需要确认。

```powershell
if (-not (Test-Path config/models.local.json)) { Copy-Item config/models.example.json config/models.local.json }
notepad config/models.local.json
python -m tools.gateway probe --model deepseek-flash --send
python -m tools.gateway probe --model kimi --send
```

4. 如果探测成功，可直接把 `START_DEEPSEEK.md` 的启动指令发给 Harness。你也可以先发指令，让它完成不依赖密钥的任务；密钥由你本人通过本地终端配置，发现与探测由 Harness 在批准网络访问后执行。若访问 `127.0.0.1` 被沙箱拦截，只对本地网关命令批准必要权限，或由你自己执行；不要关闭全局安全策略。
5. Gemini 独立研究：将 `docs/gemini/R01_PROMPT.md` 和 `R04_PROMPT.md` 分别提交 Gemini；报告存入 `docs/research/`，或先存入 `reports/public-input/`（该目录不自动外发）。交由 Harness 核验与整合。无需 Gemini API。

## 2. 工具使用

```powershell
python -m tools.gateway discover
python -m tools.gateway probe --model kimi --send
python -m tools.gateway tools-probe --model kimi --send
# /responses 2026-11-27 实测为 HTTP 404，不属于当前反代的可用协议
# python -m tools.gateway probe --model kimi --protocol responses --send
python -m tools.gateway bench --model deepseek-flash --send
python -m tools.gateway run --task R05 --model kimi --send
python -m tools.gateway batch --job R03:kimi --job R05:deepseek-flash --job R07:glm --send
```

`--send` 仅用于已授权的公共研究、合成数据。任何额外文件必须先由用户确认可公开，放入 `reports/public-input/`，再显式调用：

```powershell
python -m tools.gateway run --task R11 --model hy --public-file approved-design.md --send
```

第三方模型只是提供建议，不获得文件系统/工具执行权限。模型没有真实联网能力时，返回的引用只算线索，必须由 Harness 或 Gemini 用一手资料核查。`/responses` 是可选兼容性探测，不是使用网关的必需条件；如果 `/chat/completions` 不兼容，需要调整适配器，而非直接替换 Harness 官方主模型。

网关返回运行结果及 JSON 路径，原始输出位于 `reports/raw/`，必须核查后才能形成正式报告。探测/评测非零退出代表失败或未完全通过。用量只在反代返回时记录，不编造费用。无自动故障切换，只有明确 HTTP 429 的一次有限重试，避免不必要的重复调用；失败后根据证据选择其他可用模型。

只读资产初步盘点（**先由你确认具体路径**）：

```powershell
python -m tools.audit --root "D:\Books" --confirm-read-only
```

也可以把 `config/assets.example.json` 复制为 `config/assets.local.json`，填入经过你确认的授权目录，并执行 `python -m tools.audit --config --confirm-read-only`。默认不扫描任何路径，不能用根盘或整个用户目录。只统计扩展名/大小，跳过链接，不读取正文，不进行云文件下载；Windows 上跳过重解析点（包括部分云占位文件及联接），对云资源及缺少权限的情况仍需人工检查。它是 R09 的初筛而不是完整审计。

## 3. 文档导航

| 文件 | 用途 |
|---|---|
| AGENTS.md | Harness 工作边界与长期约束 |
| START_DEEPSEEK.md | 一次性启动指令 |
| PROJECT.md | 项目章程与产品基线 |
| PHASE_0.md | 预研执行流程、关卡与交付物 |
| MODELS.md | 多模型架构、映射、用量、安全 |
| docs/RESEARCH_TASKS.md | 12 个专项任务完整说明 |
| docs/DEVELOPMENT.md | 数据、插件、AI、同步与后续开发草案 |
| ACCEPTANCE.md | 预研、网关、V0.1 验收标准 |
| docs/gemini/ | 独立 Gemini 专项研究提示词 |
| config/ | 无密钥示例配置、公共任务文本 |
| tools/ | 可运行网关、预检、只读资产审计 |
| tests/ | 离线模拟测试 |
| docs/STARTER_VERIFICATION.md | 启动包实际验证与未验证事项 |
| sandbox/fixtures/ | 合成模型评测数据 |

`vault-template/`、`plugins/`、`services/` 是下一阶段占位，不包含已实现生产功能。不要直接在这些目录上构建正式 Vault；Phase 0 完成并经用户批准后再开始。
