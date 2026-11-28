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


# 12 cross-domain synthetic captures. Each maps to a different domain mix.
DEMO_CAPTURES = [
    ('盈利却没有现金的问题', '为什么一家店盈利却没钱发工资？', 'question'),
    ('画作《冷链》的配色', '展览上的“冷链”是画作标题，我想记录灰蓝配色。', 'idea'),
    ('储能投资问题', '峰谷电价变化会改变储能投资回报吗？', 'question'),
    ('排队论与门诊等待', '用排队论模型能描述三甲医院门诊的等待时长吗？', 'question'),
    ('食品加工中的水分活度', '饼干受潮变软是不是因为水分活度升高了？', 'question'),
    ('建筑遗产的颜料变色', '敦煌壁画里的铅丹颜料为什么会变黑？', 'question'),
    ('程序化生成的关卡设计', '用噪声函数生成地形关卡时，怎样保证可通行性？', 'idea'),
    ('方言词汇的记录', '家乡话里把“膝盖”叫“波棱盖”，想记下来。', 'idea'),
    ('疫苗犹豫的传播', '为什么疫苗犹豫会在特定社区里聚集出现？', 'question'),
    ('编队保持中的通信拓扑', '无人机编队换拓扑时，通信延迟怎样影响稳定性？', 'question'),
    ('雨水的花园利用', '小区雨水花园在暴雨时真的能减轻积水吗？', 'question'),
    ('版本控制里的分支策略', '团队从 Git Flow 换成 Trunk-Based 后部署频率有什么变化？', 'question'),
]

SOURCE_CARDS = [
    ('合成论文·水分活度综述', '- **作品 ID**：`work-lab-wateractivity`\n- **资产 ID**：`asset-lab-wateractivity-pdf`\n- **逻辑位置**：`{papers_lab}/water-activity-review.pdf`\n- **原件状态**：仅桌面虚拟路径，**本机无此文件，不可打开**\n- **可用性**：手机端不可打开原件；本卡摘录可离线阅读\n\n## 虚拟页码锚点\n\n`p.42`：此处为演示页码，不是已核实引文。原文讨论水分活度与微生物生长的关系。\n', 'D06;D03'),
    ('合成课程·交通流模拟', '- **作品 ID**：`work-lab-traffic`\n- **资产 ID**：`asset-lab-traffic-video`\n- **逻辑位置**：`{courses_lab}/traffic/02.mp4`\n- **原件状态**：仅桌面虚拟路径，**本机无此文件，不可打开**\n- **可用性**：手机端不可打开原件；本卡摘录可离线阅读\n\n## 虚拟时间戳锚点\n\n`ep.02@00:17:08-00:18:22`：此处为演示时间戳，不是已核实课程证据。\n', 'D04;D02'),
]

TEMPLATES = [
    ('idea', '灵感模板', '随手记。'),
    ('idea', '小知识模板', '记一条小知识或观察。分类成功不代表已核实；核实状态由你手动改。'),
    ('question', '提问模板', '写下一个想回答的问题。'),
    ('concept', '概念模板', '用自己的话解释一个概念。'),
    ('source', '来源模板', '精读后为外部资料建卡；原件留在库外，只记逻辑位置和摘录。'),
    ('research', '研究模板', '研究课题：可反驳的假设、测量方法、对照条件与结果分块记录。'),
]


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
    # --- 12+ cross-domain demo captures (execution book §7.5) ---
    for title, body, kind in DEMO_CAPTURES:
        write_note(destination, 'Inbox', title, body + '\n', kind)
    # --- two synthetic source cards: virtual PDF page + virtual course timestamp (§1 P0) ---
    for title, body, domains in SOURCE_CARDS:
        write_note(destination, 'Sources', title, body, 'source', domains)
    bases = {
      '审核队列.base': {'filters':{'and':['file.folder == "Inbox"', "ai_status == \"pending\""]},'views':[
          {'type':'table','name':'待审核（已生成建议）','order':['file.name','type','created'],
           'note':'提案状态存于 Reviews/<UUID>.json；笔记本身保持 pending，批准后才变 approved。'},
          {'type':'table','name':'全部未批准','filters':{'and':["ai_status != \"approved\""]},'order':['file.name','ai_status','created']}]},
      '灵感宇宙.base': {'filters':{'and':['file.folder == "Inbox"']},'views':[
          {'type':'table','name':'时间流','order':['file.name','ai_status','created'],'sort':['-created']},
          {'type':'table','name':'未处理','filters':{'and':["ai_status == \"pending\""]},'order':['file.name','created']},
          {'type':'table','name':'待审核','filters':{'and':["ai_status == \"pending\""]},'order':['file.name','created']},
          {'type':'table','name':'已批准','filters':{'and':["ai_status == \"approved\""]},'order':['file.name','domains','topics','created']},
          {'type':'table','name':'分类浏览','groupBy':'domains','order':['file.name','type','topics','verification']}]},
      '世界地图.base': {'filters':{'and':['file.folder == "Notes"', "ai_status == \"approved\""]},'views':[{'type':'table','name':'已批准知识','groupBy':'domains','order':['file.name','type','domains','topics','verification']}]},
      '数字图书馆.base': {'filters':{'and':['type == "source"']},'views':[{'type':'table','name':'来源卡','order':['file.name','domains','source_kind','verification','created']}]},
      '第二大脑.base': {'filters':{'and':['file.folder == "Notes"']},'views':[{'type':'table','name':'概念卡','groupBy':'domains','order':['file.name','type','understanding']}]},
      '研究院.base': {'filters':{'and':["type == \"research\""]},'views':[{'type':'table','name':'研究课题','order':['file.name','domains','verification','created']}]},
      '学习中心.base': {'filters':{'and':["type == \"question\""]},'views':[{'type':'table','name':'待解答问题','order':['file.name','domains','verification','created']}]}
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

![[../Bases/{domain}.base])
'''
        content = content.replace('![[../Bases/' + domain + '.base])', '![[../Bases/' + domain + '.base]]')
        (destination / 'Bases' / f'{domain}.base').write_text(json.dumps({'filters':{'and':[f'domains.contains("{domain}")','ai_status == "approved"']},'views':[{'type':'table','name':name,'order':['file.name','type','topics','verification']} ]},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (destination / 'World' / f'{domain}-{name}.md').write_text(content,encoding='utf-8')
    # --- five note templates (execution book §1 P0 "五类笔记模板") ---
    for kind, label, hint in TEMPLATES:
        (destination / f'System/Templates/{label}.md').write_text(f'''---
schema_version: 1
created: ""
type: {kind}
domains: []
topics: []
source_kind: personal
verification: unverified
understanding: not_assessed
ai_status: pending
privacy: private
---
{hint}

> 本文件尚未赋 id，也不会自动填时间。保存后在本目录运行
> `python tools/lab.py register Inbox/<文件名>.md` —— 工具会生成 UUID、填入 UTC 创建时间、
> 保留你的文件名和正文原字节。重跑幂等。不要把本地时间手工写成 UTC。
''',encoding='utf-8')
    (destination / 'World/世界地图.md').write_text('# 世界地图\n\n十二个领域是多归属探索入口，同一实体只有一份权威笔记。\n\n'+ '\n'.join(f'- [[{d}-{n}|{d} · {n}]]' for d,n in zip([f'D{i:02}' for i in range(1,13)],DOMAIN_NAMES))+'\n\n![[../Bases/世界地图.base]]\n',encoding='utf-8')
    (destination / 'Dashboards/灵感宇宙.md').write_text('# 灵感宇宙\n\n先保存原话，不选分类。待审记录保留原文，拒绝建议不会丢失内容。\n\n## 时间流\n\n![[../Bases/灵感宇宙.base]]\n\n> 同一个 `.base` 文件里有五个视图：时间流、未处理、待审核、已批准、分类浏览。在 Obsidian 中点击视图名切换。\n',encoding='utf-8')
    (destination / 'Dashboards/审核中心.md').write_text('# 审核中心\n\n逐条流程：`propose` 生成建议 → 在 `Reviews/` 打开建议页阅读 → 用页面上的 `--proposal` 命令批准 / 部分批准 / 拒绝链接 / 稍后。已批准的可以 `revoke` 撤销，原文不变。\n\n![[../Bases/审核队列.base]]\n\n> 模型与规则只提供建议；发布前会重验原文、候选、词表与隐私状态。\n',encoding='utf-8')
    (destination / 'Dashboards/数字图书馆.md').write_text('# 数字图书馆\n\n原件留在库外；只有精读或引用的资料生成来源卡。这里有两张合成来源卡（虚拟 PDF 页码、虚拟课程时间戳），不包含真实文件。\n\n![[../Bases/数字图书馆.base]]\n',encoding='utf-8')
    (destination / 'Dashboards/第二大脑.md').write_text('# 第二大脑\n\n个人理解与概念卡。AI 建议不会写进“我的理解”，`understanding` 只由本人填写。\n\n![[../Bases/第二大脑.base]]\n',encoding='utf-8')
    (destination / 'Dashboards/研究院.md').write_text('# 个人研究院\n\n问题、假设、证据与反证。当前只有导航与空视图，不扩展全套业务。\n\n![[../Bases/研究院.base]]\n',encoding='utf-8')
    (destination / 'Dashboards/学习中心.md').write_text('# 学习中心\n\n待解答的问题与学习记录。分类成功不代表已掌握，`understanding` 由本人评估。\n\n![[../Bases/学习中心.base]]\n',encoding='utf-8')
    for name, text in (('项目', '项目工作台：轻量导航，当前为空，不扩展业务枚举。'), ('生活', '个人生活：轻量导航，当前为空。')):
        (destination / f'Dashboards/{name}.md').write_text(f'# {name}\n\n{text}\n', encoding='utf-8')
    (destination / 'START-HERE.md').write_text('''# Knowledge OS · 独立实验库

> [!important] 合成实验环境
> 此库不包含真实私人知识，不是正式知识库。零社区插件，所有核心内容都是普通 Markdown。可以立即浏览、搜索和新建灵感；命令行审批是桌面辅助流程。

## 十个入口

| 入口 | 用途 |
|---|---|
| [[Dashboards/灵感宇宙\\|灵感宇宙]] | 时间流、未处理、待审核、已批准、分类浏览 |
| [[Dashboards/审核中心\\|待审核]] | 审核队列与逐条操作说明 |
| [[World/世界地图\\|世界地图]] | 十二个多归属领域 |
| [[Dashboards/数字图书馆\\|图书馆]] | 两张合成来源卡，原件在库外 |
| [[Dashboards/第二大脑\\|第二大脑]] | 概念卡与个人理解 |
| [[Dashboards/研究院\\|研究]] | 研究课题导航 |
| [[Dashboards/学习中心\\|学习]] | 待解答问题 |
| [[Dashboards/项目\\|项目]] | 轻量导航 |
| [[Dashboards/生活\\|生活]] | 轻量导航 |

**记录灵感 / 小知识 / 提问**：在 `Inbox/` 新建笔记，选择 `System/Templates/` 下的对应模板（灵感 / 小知识 / 提问 / 概念 / 来源），只写正文。id 由桌面工具赋值。

## 五分钟体验

1. 打开 [[Dashboards/灵感宇宙|灵感宇宙]]，切换五个视图，看 12 条跨领域演示记录。
2. 打开 [[Dashboards/审核中心|审核中心]]，对一条记录运行下方命令，阅读 `Reviews/` 里生成的建议页。
3. 批准后回到世界地图，从两个不同领域点进同一条记录。

## 桌面命令

在工程根目录执行（`Knowledge-OS-Lab` 必须保持此名称，且位于工程目录内）：

```powershell
python tools/lab.py validate
python tools/lab.py capture --text "为什么一家店盈利却没钱发工资？" --privacy synthetic
python tools/lab.py propose <UUID>              # 本地规则，零出站
python tools/lab.py propose <UUID> --send       # 仅 synthetic，经网关由模型在候选内选择
python tools/lab.py review <UUID> --proposal <提议ID> --yes
```

## 原生录入（在 Obsidian 里直接写）

在 `Inbox/` 新建笔记，选 `System/Templates/` 下的模板，只写正文。模板不含 id，也不自动填时间。保存后：

```powershell
python tools/lab.py register Inbox/<文件名>.md --privacy synthetic   # 生成 UUID、填 UTC 时间、保留文件名和正文字节；重跑幂等
```

`--send` 的门禁检查**整个 payload**：当前记录和每一个候选都必须 privacy 和 source_kind 都是 synthetic，文件名/路径不出站，任何一项不满足就不发请求。自由输入默认 private，永远只走本地。

## 审核、稍后与撤销

```powershell
python tools/lab.py review <UUID> --proposal <提议ID> --accept <候选UUID> --yes   # 只接受部分
python tools/lab.py review <UUID> --proposal <提议ID> --reject-links "语义不匹配" --yes
python tools/lab.py defer <UUID> --proposal <提议ID>      # 稍后
python tools/lab.py reopen <UUID>                          # 重开（内容不变则提议 ID 不变）
python tools/lab.py revoke <UUID> --reason "误批准" --yes  # 撤销已批准的，原文不变；若审批后笔记被改过则拒绝
python tools/lab.py recover                                 # 先重放事务日志，再重放未应用回执；损坏项隔离、健康项继续
python tools/lab.py relink                                  # 候选改名/移动后，按回执中的目标 ID 重建链接
```

没有任何 frontmatter、空文件或模板原样文件不会被当成知识记录，也不会阻断其他笔记；它们进入待注册队列（`validate` 的 `pending_registrations`），用 `register` 出队。

提议 ID 由内容哈希决定：建议、模型输出、词表或候选任一变化都会生成新 ID，旧 ID 批准会被拒绝。

## 边界

没有自动同步、付费、备份到网盘或生产迁移。手机端未做鸿蒙真机测试。GUI 中的 Bases 视图与双链显示尚未在真实客户端走查。
''',encoding='utf-8')
    bookmarks = {'items': [{'type': 'file', 'ctime': 1795800000000, 'title': title, 'path': path}
                            for title, path in [('开始这里', 'START-HERE.md'), ('灵感宇宙', 'Dashboards/灵感宇宙.md'),
                                                ('审核中心', 'Dashboards/审核中心.md'), ('世界地图', 'World/世界地图.md'),
                                                ('数字图书馆', 'Dashboards/数字图书馆.md')]]}
    (destination / '.obsidian' / 'bookmarks.json').write_text(json.dumps(bookmarks, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (destination / 'System/EXPERIMENT.json').write_text(json.dumps({'name':'Knowledge-OS-Lab','instance_id':'knowledge-os-lab-v1','synthetic_only':True,'schema_version':1,'vocab_version':registry['vocab_version'],'community_plugins':0},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    raise SystemExit('Use tools/lab.py init instead.')
