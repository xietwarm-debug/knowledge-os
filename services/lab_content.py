"""Author the complete synthetic experiment vault, never an existing user vault."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID, uuid5, NAMESPACE_URL

from services.vault_core import now, write_document

ROOT = Path(__file__).resolve().parents[1]
DOMAIN_NAMES = ['数学与基础科学','信息与计算技术','生命科学与医疗健康','工程、制造与基础设施','能源、资源与生态环境','农业与食品','经济、金融与商业','政治、法律与国际关系','社会、人口与教育','心理、行为与认知','历史、哲学与宗教','文化、艺术与传播']
CONCEPTS = [
    ('现金流','D07','T-0006',['周转资金','现金周转'],'现金收付与账面利润属于不同观察维度；应结合回款和付款时点理解。'),
    ('能源经济学','D05;D07','T-0003',['电力市场经济'],'研究能源价格、市场激励与投资行为的关系，不等于电站物理工程。'),
    ('人工智能','D02','T-0001',['AI','机器学习'],'合成概念卡：讨论机器学习、推理和生成技术；使用工具不自动意味着研究工具。'),
    ('游戏设计','D12;D02','T-0002',['互动叙事','玩法设计'],'玩法、反馈和叙事共同构成体验；商业估值不在本概念范围。'),
    ('向量检索','D02','T-0007',['语义向量召回'],'把内容编码为向量寻找相似候选；相似性不证明关系成立。'),
    ('冷链物流','D04;D06','T-0008',['冷链运输','冷藏供应链'],'易腐物品的低温运输与仓储；若“冷链”是艺术作品标题，应拒绝此链接。'),
    ('食物浪费','D06;D05','T-0005',['餐饮剩饭'],'食品供应和消费中剩余、损耗与环境负担的合成议题卡。'),
    ('电力供应','D04;D05','T-0004',['电网运营'],'电力生产、输配、供应与调度的产业边界示例。'),
]


def note_id(title):
    value = uuid5(NAMESPACE_URL, 'https://knowledge-os.invalid/lab/' + title)
    # Deterministic fixture IDs with RFC 9562 UUIDv4 version/variant bits.
    return str(UUID(bytes=bytes([*value.bytes[:6], 0x40 | (value.bytes[6] & 0x0f), 0x80 | (value.bytes[7] & 0x3f), *value.bytes[8:]])))


def metadata(note_id_value, kind, domains='', topics='', source='synthetic'):
    return {'id':note_id_value, 'schema_version':1, 'created':'2026-11-27T12:00:00Z', 'type':kind,
            'domains':domains.split(';') if domains else [], 'topics':topics.split(';') if topics else [],
            'source_kind':source, 'verification':'unverified', 'understanding':'not_assessed',
            'ai_status':'approved' if kind in ('concept','source') else 'pending', 'privacy':'synthetic'}


def write_note(root, directory, title, body, kind='concept', domains='', topics=''):
    meta = metadata(note_id(title), kind, domains, topics)
    path = root / directory / (meta['id'] + '.md')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(write_document({'newline':b'\n','body':(f'# {title}\n\n'+body).encode('utf-8')}, meta))
    return meta['id']


def build(destination):
    destination.mkdir(parents=True, exist_ok=True)
    obsidian = destination / '.obsidian'
    obsidian.mkdir(exist_ok=True)
    configs = {
        'app.json': {'alwaysUpdateLinks':True,'newFileLocation':'folder','newFileFolderPath':'Inbox','attachmentFolderPath':'Attachments','showUnsupportedFiles':False,'promptDelete':True},
        'core-plugins.json': {'file-explorer':True,'global-search':True,'switcher':True,'graph':True,'backlink':True,'outgoing-link':True,'tag-pane':True,'properties':True,'page-preview':True,'templates':True,'note-composer':True,'command-palette':True,'editor-status':True,'markdown-importer':False,'word-count':True,'file-recovery':True,'bases':True},
        'community-plugins.json': [],
        'templates.json': {'folder':'System/Templates'},
        'appearance.json': {'theme':'obsidian'},
    }
    for name, obj in configs.items():
        (obsidian / name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (obsidian / 'workspace.json').write_text(json.dumps({'main':{'id':'lab-main','type':'split','children':[{'id':'lab-editor','type':'leaf','state':{'type':'markdown','state':{'file':'START-HERE.md','mode':'source','source':False}}}]}},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for directory in ('Inbox','Notes','Sources','World','Reviews','Receipts','System/Templates','Bases','Attachments','Dashboards'):
        (destination / directory).mkdir(parents=True, exist_ok=True)
    registry = json.loads((ROOT / 'config/taxonomy_registry.v1.json').read_text(encoding='utf-8'))
    (destination / 'System/taxonomy.json').write_text(json.dumps(registry,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for title, domains, topics, aliases, text in CONCEPTS:
        meta = metadata(note_id(title),'concept',domains,topics)
        meta['aliases'] = aliases
        path = destination / 'Notes' / (meta['id']+'.md')
        path.write_bytes(write_document({'newline':b'\n','body':(f'# {title}\n\n{text}\n\n## 我的理解\n\n这是供实验的合成说明，不代表已核实的事实。\n').encode('utf-8')},meta))
    write_note(destination,'Inbox','盈利却没有现金的问题','为什么一家店盈利却没钱发工资？\n','idea')
    write_note(destination,'Inbox','画作《冷链》的配色','展览上的“冷链”是画作标题，我想记录灰蓝配色。\n','idea')
    write_note(destination,'Inbox','储能投资问题','峰谷电价变化会改变储能投资回报吗？\n','idea')
    write_note(destination,'Sources','合成课程·交通流示例','- **作品 ID**：`work-lab-traffic`\n- **资产 ID**：`asset-lab-traffic`\n- **逻辑位置**：`{courses_lab}/traffic/02.mp4`\n- **可用性**：仅用于说明位置映射，没有实际视频文件。\n\n## 合成摘录\n\n`00:17:08`：此处为演示时间戳，不是已核实课程证据。\n','source','D02;D04')
    bases = {
      '审核队列.base': {'filters':{'or':["ai_status == \"pending\"", "ai_status == \"review\""]},'views':[{'type':'table','name':'待审核灵感','order':['file.name','type','domains','ai_status','created']}]},
      '灵感宇宙.base': {'filters':{'and':['file.folder == "Inbox"']},'views':[{'type':'table','name':'全部捕获','order':['file.name','type','domains','topics','ai_status','created']}]},
      '世界地图.base': {'filters':{'or':['ai_status == "approved"']},'views':[{'type':'table','name':'已批准知识','groupBy':'domains','order':['file.name','type','domains','topics','verification']}]},
      '数字图书馆.base': {'filters':{'and':['type == "source"']},'views':[{'type':'table','name':'来源卡','order':['file.name','domains','source_kind','verification','created']}]}
    }
    for name, obj in bases.items():
        (destination / 'Bases' / name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for i, name in enumerate(DOMAIN_NAMES,1):
        domain=f'D{i:02}'
        definition=next(d for d in registry['domains'] if d['id']==domain)
        content=f'''---
id: "{note_id(domain)}"
type: concept
created: "2026-11-27T12:00:00Z"
domains: ["{domain}"]
topics: []
source_kind: synthetic
verification: unverified
understanding: not_assessed
ai_status: approved
privacy: synthetic
---
# {domain} · {name}

**范围**：{definition['includes']}。

本页是世界地图入口，不复制知识正文。打开下方视图查看当前领域的已批准记录；同一笔记可属于多个领域。

![[../Bases/{domain}.base]]
'''
        (destination / 'Bases' / f'{domain}.base').write_text(json.dumps({'filters':{'and':[f'domains.contains("{domain}")','ai_status == "approved"']},'views':[{'type':'table','name':name,'order':['file.name','type','topics','verification']} ]},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (destination / 'World' / f'{domain}-{name}.md').write_text(content,encoding='utf-8')
    (destination / 'System/Templates/灵感模板.md').write_text('''---
schema_version: 1
created: "{{date}}T{{time}}Z"
type: idea
domains: []
topics: []
source_kind: personal
verification: unverified
understanding: not_assessed
ai_status: pending
privacy: private
---
在这里只写原话。id 由捕获工具生成，不要手填。分类与链接由桌面工具生成建议，人工审核后发布。
''',encoding='utf-8')
    (destination / 'World/世界地图.md').write_text('# 世界地图\n\n十二个领域是多归属探索入口，同一实体只有一份权威笔记。\n\n'+ '\n'.join(f'- [[{d}-{n}|{d} · {n}]]' for d,n in zip([f'D{i:02}' for i in range(1,13)],DOMAIN_NAMES))+'\n\n![[../Bases/世界地图.base]]\n',encoding='utf-8')
    (destination / 'Dashboards/灵感宇宙.md').write_text('# 灵感宇宙\n\n先保存原话，不选分类。待审记录保留原文，拒绝建议不会丢失内容。\n\n![[../Bases/灵感宇宙.base]]\n',encoding='utf-8')
    (destination / 'Dashboards/审核中心.md').write_text('# 审核中心\n\n使用工程目录的 `python tools/lab.py propose <UUID>` 生成建议，阅读输出后用 `review <UUID> --yes` 批准；`--accept <目标UUID>` 可只接受部分链接，`--reject-links "原因"` 可拒绝全部链接。\n\n![[../Bases/审核队列.base]]\n\n> 模型与规则只提供建议；发布前会重验原文和候选版本。没有客户端内一键审批插件。\n',encoding='utf-8')
    (destination / 'Dashboards/数字图书馆.md').write_text('# 数字图书馆\n\n原件留在库外；只有精读或引用的资料生成来源卡。这里展示合成资产映射，不包含真实私人文件。\n\n![[../Bases/数字图书馆.base]]\n',encoding='utf-8')
    (destination / 'START-HERE.md').write_text('''# Knowledge OS · 独立实验库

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

审核前在 `Reviews/` 打开对应的 Markdown 建议页，页面顶部写明本页的提议 ID。批准时必须用 `--proposal` 回传你读过的那个 ID，防止中途重新提议后批准了没看过的内容：

```powershell
python tools/lab.py review <UUID> --proposal <提议ID> --yes
```

只接受部分链接：追加 `--accept <候选UUID>`；拒绝所有链接：追加 `--reject-links "语义不匹配"`。原文始终不变，批准后回到世界地图或 Backlinks 查看关系。`recover` 只重放尚未应用的回执，失效的回执会被标记为 stale 而不写入。

## 隐私与边界

自由输入默认 private，仅本地规则处理，远程 AI 不接受此库的任意内容。没有自动同步、付费、备份到网盘或生产迁移。手机端可在用户自行选择的路径打开此库，但当前未做鸿蒙真机测试。
''',encoding='utf-8')
    (destination / 'System/EXPERIMENT.json').write_text(json.dumps({'name':'Knowledge-OS-Lab','synthetic_only':True,'schema_version':1,'vocab_version':registry['vocab_version'],'community_plugins':0},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    raise SystemExit('Use tools/lab.py init instead.')
