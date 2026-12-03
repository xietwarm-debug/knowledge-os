"""Author the complete synthetic experiment vault, never an existing user vault."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID, uuid5, NAMESPACE_URL

from services.lab_bases import write_bases
from services.vault_core import now, write_document

ROOT = Path(__file__).resolve().parents[1]
DOMAIN_NAMES = [
    '数学与基础科学', '信息与计算技术', '生命科学与医疗健康', '工程、制造与基础设施',
    '能源、资源与生态环境', '农业与食品', '经济、金融与商业', '政治、法律与国际关系',
    '社会、人口与教育', '心理、行为与认知', '历史、哲学与宗教', '文化、艺术与传播',
]
CONCEPTS = [
    ('现金流', 'D07', 'T-0006', ['周转资金', '现金周转'], '现金收付与账面利润属于不同观察维度；应结合回款和付款时点理解。'),
    ('能源经济学', 'D05;D07', 'T-0003', ['电力市场经济'], '研究能源价格、市场激励与投资行为的关系，不等于电站物理工程。'),
    ('人工智能', 'D02', 'T-0001', ['AI', '机器学习'], '合成概念卡：讨论机器学习、推理和生成技术；使用工具不自动意味着研究工具。'),
    ('游戏设计', 'D12;D02', 'T-0002', ['互动叙事', '玩法设计'], '玩法、反馈和叙事共同构成体验；商业估值不在本概念范围。'),
    ('向量检索', 'D02', 'T-0007', ['语义向量召回'], '把内容编码为向量寻找相似候选；相似性不证明关系成立。'),
    ('冷链物流', 'D04;D06', 'T-0008', ['冷链运输', '冷藏供应链'], '易腐物品的低温运输与仓储；若“冷链”是艺术作品标题，应拒绝此链接。'),
    ('食物浪费', 'D06;D05', 'T-0005', ['餐饮剩饭'], '食品供应和消费中剩余、损耗与环境负担的合成议题卡。'),
    ('电力供应', 'D04;D05', 'T-0004', ['电网运营'], '电力生产、输配、供应与调度的产业边界示例。'),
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
    ('合成论文·水分活度综述',
     '- **作品 ID**：`work-lab-wateractivity`\n- **资产 ID**：`asset-lab-wateractivity-pdf`\n- **逻辑位置**：`{papers_lab}/water-activity-review.pdf`\n- **原件状态**：仅桌面虚拟路径，**本机无此文件，不可打开**\n- **可用性**：手机端不可打开原件；本卡摘录可离线阅读\n\n## 虚拟页码锚点\n\n`p.42`：此处为演示页码，不是已核实引文。原文讨论水分活度与微生物生长的关系。\n',
     'D06;D03', 'pdf_ebook', '合成研究组'),
    ('合成课程·交通流模拟',
     '- **作品 ID**：`work-lab-traffic`\n- **资产 ID**：`asset-lab-traffic-video`\n- **逻辑位置**：`{courses_lab}/traffic/02.mp4`\n- **原件状态**：仅桌面虚拟路径，**本机无此文件，不可打开**\n- **可用性**：手机端不可打开原件；本卡摘录可离线阅读\n\n## 虚拟时间戳锚点\n\n`ep.02@00:17:08-00:18:22`：此处为演示时间戳，不是已核实课程证据。\n',
     'D04;D02', 'video_course', '合成讲师'),
]

TEMPLATES = [
    ('idea', '灵感模板', '随手记。'),
    ('idea', '小知识模板', '记一条小知识或观察。分类成功不代表已核实；核实状态由你手动改。'),
    ('question', '提问模板', '写下一个想回答的问题。'),
    ('concept', '概念模板', '用自己的话解释一个概念。'),
    ('source', '来源模板', '精读后为外部资料建卡；原件留在库外，只记逻辑位置和摘录。'),
    ('research', '研究模板', '研究课题：可反驳的假设、测量方法、对照条件与结果分块记录。'),
    ('concept', '项目模板', '项目目标、相关知识、关键决策与待办事项。'),
]


def metadata(note_id_value, kind, domains='', topics='', source='synthetic'):
    return {
        'id': note_id_value, 'schema_version': 1, 'created': '2026-11-27T12:00:00Z', 'type': kind,
        'domains': domains.split(';') if domains else [], 'topics': topics.split(';') if topics else [],
        'source_kind': source, 'verification': 'unverified', 'understanding': 'not_assessed',
        'ai_status': 'approved' if kind in ('concept', 'source') else 'pending', 'privacy': 'synthetic',
    }


def write_note(root, directory, title, body, kind='concept', domains='', topics='', extra=None):
    meta = metadata(note_id(title), kind, domains, topics)
    if extra:
        meta.update(extra)
    path = root / directory / (title + '.md')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(write_document({'newline': b'\n', 'body': (f'# {title}\n\n' + body).encode('utf-8')}, meta))
    return meta['id']


def build(destination):
    destination.mkdir(parents=True, exist_ok=True)
    obsidian = destination / '.obsidian'
    obsidian.mkdir(exist_ok=True)
    configs = {
        'app.json': {
            'alwaysUpdateLinks': True, 'newFileLocation': 'folder', 'newFileFolderPath': 'Inbox',
            'attachmentFolderPath': 'Attachments', 'showUnsupportedFiles': False, 'promptDelete': True,
        },
        'core-plugins.json': {
            'file-explorer': True, 'global-search': True, 'switcher': True, 'graph': True, 'backlink': True,
            'outgoing-link': True, 'tag-pane': True, 'properties': True, 'page-preview': True, 'templates': True,
            'note-composer': True, 'command-palette': True, 'editor-status': True, 'markdown-importer': False,
            'word-count': True, 'file-recovery': True, 'bases': True, 'bookmarks': True,
        },
        'community-plugins.json': [],
        'templates.json': {'folder': 'System/Templates'},
        'appearance.json': {'theme': 'obsidian'},
    }
    for name, obj in configs.items():
        (obsidian / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for directory in ('Inbox', 'Notes', 'Sources', 'Archive', 'World', 'Reviews', 'Receipts',
                      'System/Templates', 'Bases', 'Attachments', 'Dashboards'):
        (destination / directory).mkdir(parents=True, exist_ok=True)
    registry = json.loads((ROOT / 'config/taxonomy_registry.v1.json').read_text(encoding='utf-8'))
    (destination / 'System/taxonomy.json').write_text(json.dumps(registry, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for title, domains, topics, aliases, text in CONCEPTS:
        meta = metadata(note_id(title), 'concept', domains, topics)
        meta['aliases'] = aliases
        path = destination / 'Notes' / (title + '.md')
        path.write_bytes(write_document(
            {'newline': b'\n', 'body': (f'# {title}\n\n{text}\n\n## 我的理解\n\n这是供实验的合成说明，不代表已核实的事实。\n').encode('utf-8')},
            meta,
        ))
    for title, body, kind in DEMO_CAPTURES:
        write_note(destination, 'Inbox', title, body + '\n', kind)
    for title, body, domains, mtype, author in SOURCE_CARDS:
        write_note(destination, 'Sources', title, body, 'source', domains,
                   extra={'material_type': mtype, 'author': author, 'reading_status': 'reading'})
    write_bases(destination, registry)
    for i, name in enumerate(DOMAIN_NAMES, 1):
        domain = f'D{i:02}'
        definition = next(d for d in registry['domains'] if d['id'] == domain)
        excludes = definition.get('excludes', '')
        exclude_line = f'\n\n**边界说明**：{excludes}。' if excludes else ''
        content = f'''---
aliases: ["{domain}-{name}"]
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
cssclasses: [kos-portal]
---
# {name}

[[World/世界地图|← 返回世界地图]] · [[首页|返回首页]]

**纳入范围**：{definition['includes']}。{exclude_line}

## 五维主题导航

```kos-domain-topics
{domain}
```

## 本领域已归类记录

![[Bases/{domain}.base]]
'''
        (destination / 'World' / f'{name}.md').write_text(content, encoding='utf-8')
    for kind, label, hint in TEMPLATES:
        role_line = 'workspace_role: project\nproject_status: active\n' if label == '项目模板' else ''
        (destination / f'System/Templates/{label}.md').write_text(
            f'''---
schema_version: 1
created: ""
type: {kind}
{role_line}domains: []
topics: []
source_kind: personal
verification: unverified
understanding: not_assessed
ai_status: pending
privacy: private
---
{hint}
''',
            encoding='utf-8',
        )
    from services.product_portals import configure, write_portals
    write_portals(destination, DOMAIN_NAMES, mode='lab')
    configure(destination)
    from tools.install_plugin import install
    install(destination)
    (destination / 'System/EXPERIMENT.json').write_text(
        json.dumps({'name': 'Knowledge-OS-Lab', 'instance_id': 'knowledge-os-lab-v1', 'synthetic_only': True,
                    'schema_version': 1, 'vocab_version': registry['vocab_version'], 'community_plugins': 0},
                   ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
    )


if __name__ == '__main__':
    raise SystemExit('Use tools/lab.py init instead.')
