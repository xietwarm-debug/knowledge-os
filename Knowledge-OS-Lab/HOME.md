---
schema_version: 1
type: index
created: "2026-11-28T00:00:00Z"
domains: ["D02"]
topics: []
source_kind: synthetic
verification: unverified
understanding: not_assessed
ai_status: approved
privacy: synthetic
---

# 🏠 Knowledge OS · 首页

> 这是实验库。全部内容为合成数据，用于验证「记录 → 建议 → 人工审核 → 知识网络」闭环。

## 三个动作就够了

| 我想… | 怎么做 | 快捷键 |
|---|---|---|
| **记一句话** | 左侧 ribbon 的 ➕，或命令面板搜 `Knowledge OS: 快速捕获` | `Ctrl/Cmd + Shift + K` |
| **处理待审核** | ribbon 的 ✅，或 `Knowledge OS: 打开审核面板` | — |
| **找一条笔记** | ribbon 的 🔍，或 `Knowledge OS: 中文检索` | — |

捕获后不需要记任何编号：笔记进 `Inbox`，审核面板自动列出建议的领域、主题与可关联概念卡，你勾选决定批准哪几条。

## 审核面板会告诉你什么

- **建议领域**：最多 3 个，来自受控词表 D01–D12
- **候选关联**：每条都有关系类型与理由，可单独勾选
- **来源**：本地规则或远程模型（远程只处理合成内容）

## 知识地图

按领域浏览：[D01 数学与基础科学](Bases/D01.base) · [D02 信息与计算技术](Bases/D02.base) · [D03 生命与健康](Bases/D03.base) · [D04 工程与制造](Bases/D04.base) · [D05 资源与环境](Bases/D05.base) · [D06 社会与生活](Bases/D06.base) · [D07 经济与商业](Bases/D07.base) · [D08 制度与治理](Bases/D08.base) · [D09 教育与社会流动](Bases/D09.base) · [D10 认知与心理](Bases/D10.base) · [D11 人文与伦理](Bases/D11.base) · [D12 文化与媒介](Bases/D12.base)

其它视图：[灵感宇宙](Bases/灵感宇宙.base) · [审核队列](Bases/审核队列.base) · [世界地图](Bases/世界地图.base) · [学习中心](Bases/学习中心.base) · [研究院](Bases/研究院.base) · [数字图书馆](Bases/数字图书馆.base) · [第二大脑](Bases/第二大脑.base)

## 灵感宇宙的五个视角

全部灵感 · 待审核 · 已发布 · 按领域 · 最近捕获 —— 见 `Bases/灵感宇宙.base`。

## 安全边界

- **原文永不改写**：批准只在属性区追加分类与链接，正文逐字节保留。
- **私人记录永不外发**：隐私选「私人」时请求在发送前被拒绝，零出站。
- **所有建议都要人批准**：没有自动发布路径。
- **历史不可篡改**：每次批准留下回执，撤销是追加事件而非删除历史。

## 遇到问题

| 症状 | 处理 |
|---|---|
| 插件调不动引擎 | 设置 → Knowledge OS，检查「引擎目录」与「Python 路径」 |
| 笔记不出现在审核面板 | 它可能还没有 UUID；用 `register` 注册，或重新捕获到 Inbox |
| 想了解完整机制 | [[START-HERE]] |
