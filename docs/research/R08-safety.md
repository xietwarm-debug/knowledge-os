# R08 · 鸿蒙离线捕获、同步与可恢复备份

2026-11-27。Windows + 鸿蒙 OS，型号、系统版本、客户端来源、可用文件目录均待验证。**眼下可交付的基线是本地 Markdown；跨端渠道只在实际设备通过兼容性测试并获授权后选用一个。** 本阶段完成公开文档核对、内存中的合成恢复检查。未订阅、未连接远端库、未上传文件，真机同步及独立介质恢复尚待验证。

## 手机条件决定能否使用原生流程

- Obsidian 官方移动下载提供 iOS 和 Android APK，未在官方发行页找到 HarmonyOS 原生应用条目。具有 Android 应用环境的早期鸿蒙机型，先在设备上确认 Obsidian 版本、独立实验目录可见性和重新打开能力。Android 帮助区分设备存储与应用私有存储，后者影响外部工具、导出和卸载后的恢复。[官方下载](https://obsidian.md/download) · [Android 存储](https://obsidian.md/help/android)
- NEXT / HarmonyOS 5 及以上，华为说明部分 Android 应用可由兼容服务提供，互联网安装包可否安装取决于实际支持。不得把 APK、插件的移动标志或 Android 应用市场列表用作鸿蒙兼容结论。无需为实验关闭系统保护或导入私人云账号。若不可用，退回手机本地可离线保存、能导出 UTF-8 文本的编辑器，先用合成单条记录经用户控制的本地文件传递交给桌面。手机双向审核、自动追平与 10 秒目标仍待实测。[华为安装说明](https://consumer.huawei.com/cn/support/content/zh-cn16061787/)

## 同步选择与付费边界

| 路线 | 数据流、容量、历史、成本 | 决定 |
|---|---|---|
| Obsidian Sync Standard | 官方价每人月付 US$5，年付折算每月 US$4；1 库、总量 1 GB、单文件 5 MB、笔记历史 1 个月。版本历史和附件占用容量，满额同步暂停。 | 如果鸿蒙实机可用、笔记与小附件能装下，且用户批准费用及具体同步内容，这是首选。大文件留在库外。 |
| Obsidian Sync Plus | 月付 US$10，年付折算每月 US$8；10 库、10 GB 起、单文件 200 MB、笔记历史 12 个月；付费扩容可至 100 GB。附件历史最多约两周。 | 目前缺乏需要升级的数据。所有价格是官网美元挂牌价，税、渠道、汇率及最终账单未知。 |
| Syncthing 桌面 + Android 社区分支 | 点对点，端到端传输保护，依赖双方可达及设备可用空间；保存多版本需在各端配置。远端删除/替换可触发版本保留，不能覆盖各种本地误操作。无官方订阅额；运维和设备在线有成本。 | 只有在已证实的 Android 环境中才评估免费替代。官方 Android 包停维，社区分支 v2.1.7.1 / 2026-11-24，核心 v2.1.7 / 2026-10-21，MPL-2.0。不能推断有鸿蒙客户端、后台保活或容器共享目录权限。 |
| 本地文件交接 | 手机每条单独导出，桌面按稳定捕获 ID 去重；冲突保留两份并人工对照。费用取决于已有设备。 | 同步渠道未验证前的降级方案。先测重启、脱网、往返导出和恢复；它不满足自动双向同步验收。 |

来源：[官方价格](https://obsidian.md/sync) · [容量与版本保留](https://obsidian.md/help/sync/plans) · [跨设备方案](https://obsidian.md/help/sync-notes) · [Syncthing](https://github.com/syncthing/syncthing/tree/v2.1.7) · [Android 社区分支](https://github.com/Catfriend1/syncthing-android/releases/tag/v2.1.7.1) · [同步冲突](https://docs.syncthing.net/users/syncing.html) · [文件版本](https://docs.syncthing.net/users/versioning.html)。

启用官方 Sync 时选默认端到端加密，恢复口令分开保管。本地 Vault 仍需操作系统设备保护。先排除库外资产、缓存、索引、机器路径映射、凭证和日志；逐设备配置附件和插件/设置同步开关，社区插件及其配置保持关闭。插件更新可能需要对端重启才能生效。Markdown 默认文本合并；Canvas 等其他文件可能按较新版本取胜；设置 JSON 合并键。1.9.7 起可选择每台设备生成冲突副本。实验库两端先开启副本，重复 ID 或冲突文件先隔离、停止有关写入，人工保留两端文本后再建立新建议。避免同一库并行开启第二套双向同步。[加密范围](https://obsidian.md/help/sync/security) · [过滤设置](https://obsidian.md/help/sync/settings) · [冲突语义](https://obsidian.md/help/sync/troubleshoot)

## 故障与恢复的可执行验收

| 情况 | 操作和观察 | 通过条件 |
|---|---|---|
| 手机断网、桌面关机 | 在实验库保存 A/B 两条，关闭再打开；桌面恢复后先接收，后处理 | 本地重开见原文；桌面输入 ID 各一份，未收齐之前保持待处理；没有后台在线假设。 |
| 双端同时改同一记录 | 在两个副本分别追加不同合成句，重连并检查冲突副本，尝试批准旧建议 | 两段可恢复，旧 hash 被拒绝；人工处理前不自动重新提交。 |
| 已批准后断电或重跑 | 对同一个建议再次执行；干预测试加入缺目标、越权删除或大范围改写 | 相同输入无第二次链接；异常操作拒绝，受影响条目标记重审，日志只含匿名事件、数量、版本与错误类型。 |
| 误删或同步删除传播 | 关闭同步，选删除前独立快照，恢复到新的离线实验目录 | 核对 ID、文件数、逐文件 SHA-256、附件与已批准链接；用户验收后才能决定如何回到工作副本。 |

建议每日在独立 HDD 留版本化快照并定期断开；用户若接受，可将**已加密的独立备份**送到另外的位置，先确认预算、目的地、覆盖范围和恢复口令保管。百度网盘 API/自动下载/一致性均未核验。提议 RPO 24 小时，每月恢复一次，记录实际 RTO 后再承诺目标。手机尚未传到桌面的原文超出桌面备份覆盖，界面应明确“仅本机”。restic 0.20.0（BSD-2-Clause）支持恢复指定快照到新目录；凭证与库分开，保留一份离线恢复办法。[Obsidian 备份建议](https://obsidian.md/help/backup) · [restic 恢复指南](https://restic.readthedocs.io/en/stable/050_restore.html)

**已执行的合成检查**：Python 标准库在内存归档三条记录（两个 Markdown 字节串和一个资产索引字节串），归档后修改第一个源记录。恢复三条 SHA-256 清单仍与归档前相同；从恢复清单删一条可检测为不相等。实测输出 `exact_restore=True file_count=3 live_source_diverged=True missing_file_detected=True`。这个校验只验证快照比对思路，无法证明真实磁盘、restic、同步服务或失密后的恢复。可按以下短程序复验。

```python
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

source = {"ideas/a.md": b"# A\nraw idea", "ideas/b.md": b"# B\n[[a]]",
          "assets.txt": b"demo-id"}
expected = {k: sha256(v).hexdigest() for k, v in source.items()}
buf = BytesIO()
with ZipFile(buf, "w") as archive:
    for key, value in source.items():
        archive.writestr(key, value)
source["ideas/a.md"] += b" changed after snapshot"
with ZipFile(buf) as archive:
    restored = {k: sha256(archive.read(k)).hexdigest() for k in archive.namelist()}
assert restored == expected and sha256(source["ideas/a.md"]).hexdigest() != expected["ideas/a.md"]
restored.pop("ideas/b.md")
assert restored != expected
```

第三方插件继承宿主权限；默认 Restricted mode，只有实验库内验证过网络、读写范围和回退路径的版本才进入候选。已在会话披露的 API 凭据建议由用户本地轮换，子进程仅经网关取得凭据；日志不存令牌、正文、请求头或附件路径。机器环回端点不能证明推理留在本机。[插件安全](https://obsidian.md/help/plugin-security)
