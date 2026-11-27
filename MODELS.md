# 多模型协作与网关说明

## 原则

DeepSeek Harness 是当前工程主控，原生子代理可做独立工程/研究工作包。候选反代模型仅通过脚本进行独立文本咨询或合成评测，没有直接执行工具、访问工程或更改代码的权限。Gemini Pro 和 ChatGPT Plus 是独立会员界面，手工交接。此迁移保留项目产品需求，不改变 Harness 全局 provider 或账号。

反代固定 `http://127.0.0.1:7863/v1`（禁止非环回、重定向、系统代理转发）；本地进程不代表远端推理或保留策略。不要转发真实笔记、聊天、敏感日志、密钥或原始文件。API Key 仅由进程环境或用户本地配置提供，已在会话披露的密钥建议轮换。`config/.proxy-key` 与本地映射由 Git 忽略，不能归档含密钥的工程。

## 已发现映射（2026-11-27）

| 别名 | 实际 model ID | 已验证范围 |
|---|---|---|
| deepseek-flash | `cn:deepseek-v4.1-flash` | Chat 严格 JSON、Chat tools 单次调用 |
| deepseek-pro | `cn:deepseek-v4-pro` | 同上 |
| kimi | `cn:kimi-k3.1-pro` | 同上 |
| glm | `cn:glm-5.4` | 同上 |
| mimo | `cn:mimo-v2.6-pro` | 同上 |
| hy | `cn:hy4std` | 同上 |

这些不是质量排名，也不是本地推理或客户端直接工具执行证明。工具探测只验证返回的结构化调用参数，网关不会执行它。原生子代理可用模型由 Harness 实际目录决定，不强行指定反代型号。岗位分配以 R12 同条件合成结果和人工复核调整。

## API 工作流

- `discover`：GET /models，记录真实 ID；返回目录不保证所有型号完整能力。
- `probe --model ID --send`：POST /chat/completions 小 JSON；`--protocol responses` 可选检查 /responses。
- `tools-probe --model ID --send`：POST Chat tools，验证指定函数与参数，绝不执行工具。
- `bench --model ID --send`：24 条严格合成用例，包括多领域、无链接、未核实和提示注入，不代表真实语料准确率。
- `run`/`batch`：公共专家任务，最多 4 并发/12 任务，输出默认 2500 token。遇鉴权、计费、限流停止未开始任务。原始响应为 received 而非已验证，用量缺失记 null。
- 经人工检查的公开报告放 `reports/public-input`（单文件 64 KiB）后用 `run --public-file` 独立审查。额外材料需授权并脱敏。

无自动模型故障切换，仅 HTTP 429 有限重试。用量以反代返回记录，价格不从名称或 credit 推算；本地未持久化密钥。外部输出是待核建议，正式研究由主控核查一手来源并整合。
