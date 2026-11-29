# Phase 2 合成资产登记

在工程根目录运行下列 PowerShell 命令，可在新的隔离实验副本登记一部作品的两种格式，并为其中一种建立来源卡。

```powershell
$trial = Join-Path 'sandbox' ('tmp-assets-' + [guid]::NewGuid())
$vault = Join-Path $trial 'Knowledge-OS-Lab'
New-Item -ItemType Directory $trial | Out-Null
Copy-Item vault-lab-template $vault -Recurse
$shelf = New-Item -ItemType Directory (Join-Path $vault 'SyntheticAssets/书架') -Force
Set-Content (Join-Path $shelf '读本.txt') '第一章 合成材料'
Set-Content (Join-Path $shelf '读本.md') '# 第一章 合成材料'
python -m tools.assets --vault $vault bind-root desktop 书架
$work = python -X utf8 -m tools.assets --vault $vault create-work 合成读本 实验作者 书籍 | ConvertFrom-Json
$asset = python -X utf8 -m tools.assets --vault $vault register $work desktop 读本.txt 初版 | ConvertFrom-Json
python -m tools.assets --vault $vault register $work desktop 读本.md 排版版
python -m tools.assets --vault $vault create-source $asset 合成读本来源.md
python -m tools.assets --vault $vault verify $asset
```

登记文件后，同作品中另一个同字节副本可以用同一条 register 命令显式登记；结果增加位置并返回原资产 ID。改名后登记新相对路径，再运行 verify，原路径显示 missing，新路径显示 available。整座书架移动后，用 bind-root 将原逻辑根重新绑定至实验库 SyntheticAssets 下的新子目录。verify 同时报告根未挂载 root_offline 与同路径内容变化 changed。

权威登记在 System/asset_registry.json，合成位置映射在 System/roots.local.json，来源卡以 source_ref 引用 asset UUID。映射仅包含实验区内的相对子目录名。核验只打开指定的本地普通文件读取 SHA-256。新增资产演示限工程 sandbox 下经校验的实验副本。恢复该副本时，一并恢复 JSON、合成书架、来源卡、回执与词典。

五项独立自动化测试覆盖两格式、多副本、重复登记、改名、断根重绑、路径变化未误认、来源卡稳定、路径越界及链接拒绝、模拟磁盘写入失败后无残缺来源卡、新目录恢复后可再次核验。运行 `python -X utf8 -m unittest discover -s tests -p test_asset_registry.py -v` 可复测。本轮验证针对本地合成原型，尚未接入正式资料、外部书目平台或桌面资产浏览界面。
