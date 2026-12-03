"""Chinese navigation portals for both personal vaults and synthetic demo vaults."""
import json
from pathlib import Path

PAGES = (
    ('灵感宇宙', 'Dashboards/灵感宇宙', '随手捕获想法、小知识与观察，按时间流和卡片墙回看与整理。', '灵感宇宙'),
    ('世界地图', 'World/世界地图', '十二大世界领域与五维主题导航，区隔世界词表与个人积累。', '世界地图'),
    ('私人图书馆', 'Dashboards/私人图书馆', '登记 PDF、电子书、网页与课程，原件留库外，笔记连知识。', '数字图书馆'),
    ('第二大脑', 'Dashboards/第二大脑', '沉淀概念卡与个人理解，沿双向链接编织长期知识网络。', '第二大脑'),
    ('个人研究院', 'Dashboards/个人研究院', '研究问题 → 假设 → 证据与反证 → 阶段结论。', '研究院'),
    ('学习中心', 'Dashboards/学习中心', '问题 → 学习资料 → 个人理解，循序检验真实掌握度。', '学习中心'),
    ('项目工作台', 'Dashboards/项目工作台', '项目目标 → 相关知识 → 关键决策 → 待办事项。', None),
    ('系统设置', 'Dashboards/系统设置', '查看运行环境、AI 状态、主题词表管理、归档箱与本地备份。', None),
)
DOMAINS = ('自然与技术', '生态与生产', '社会与制度', '心智与文化')


def write_portals(root, domain_names, *, mode='lab'):
    source_kind = 'personal' if mode == 'personal' else 'synthetic'
    privacy = 'private' if mode == 'personal' else 'synthetic'

    def page(path, title, body, style='kos-portal'):
        target = root / (path + '.md')
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_text(
            f'---\nsource_kind: {source_kind}\nprivacy: {privacy}\ncssclasses: [{style}]\n---\n# {title}\n\n{body}\n',
            encoding='utf-8',
        )

    def link(path, label):
        return f'[[{path}|{label}]]'

    def embed(base):
        return f'![[Bases/{base}.base]]'

    def tile(label, path, description):
        return f'- {link(path, label)} — {description}'

    actions = '```kos-actions\n\n```'
    home = link('首页', '← 返回首页')
    nav = '\n'.join(tile(title, path, desc) for title, path, desc, _ in PAGES)

    page(
        '首页',
        '知识工作台',
        '```kos-home-overview\n\n```\n\n'
        '## 快速开始\n\n' + actions +
        '\n\n## 我的空间\n\n' + nav +
        '\n\n## 世界知识入口\n\n' +
        '\n'.join(f'- {link(f"World/{name}", name)}' for name in domain_names) +
        '\n\n## 待我确认\n\n' + link('Dashboards/审核中心', '进入审核中心') +
        ' · 阅读建议，直接修正分类或确认需要保留的知识联系。',
        'kos-home',
    )

    for title, path, desc, base in PAGES:
        parts = [home, desc]
        if title == '世界地图':
            parts.append('```kos-world-explorer\n\n```')
            for index, section in enumerate(DOMAINS):
                names = domain_names[index * 3:index * 3 + 3]
                links = [f'- {link(f"World/{name}", name)}' for name in names]
                parts += ['## ' + section, '\n'.join(links)]
            parts.append('## 已归类的笔记')
        elif title == '灵感宇宙':
            parts.append(actions)
        elif title == '私人图书馆':
            parts.append('```kos-library\n\n```')
            parts.append('## 全部资料视图')
        elif title == '学习中心':
            parts.append('```kos-workbench\nlearning\n```')
            parts.append('## 学习记录与掌握度')
        elif title == '个人研究院':
            parts.append('```kos-workbench\nresearch\n```')
            parts.append('## 研究课题库')
        elif title == '项目工作台':
            parts.append('```kos-workbench\nproject\n```')
            parts += ['## 项目协同原则', '每个项目通过双向链接复用世界地图、图书馆与第二大脑中的已有笔记，不重复拷贝正文。']
        elif title == '第二大脑':
            parts.append('```kos-workbench\nconcept\n```')
            parts.append('## 概念与知识网络')
        elif title == '系统设置':
            parts.append('```kos-system-panel\n\n```')
            parts += [
                '## 隐私与离线说明',
                '日常记录默认私密并保存在本机。未配置任何 AI 模型时，记录、浏览、世界地图、搜索、私人图书馆与手动整理均可完整离线使用。',
                '## 分类与审核原则',
                'AI 仅提出建议，绝不修改你的原文；所有分类、主题与关联均可由你直接修正、批准或撤销。',
            ]
        if base:
            parts.append(embed(base))
        page(path, title, '\n\n'.join(parts), 'kos-map' if title == '世界地图' else 'kos-portal')

    page(
        'Dashboards/审核中心',
        '审核中心',
        f'{home}\n\n阅读原文与分类建议，可直接修正领域、主题与关联，确认后再应用到笔记。\n\n{actions}\n\n{embed("审核队列")}',
    )

    for old, new, title in [
        ('HOME', '首页', '首页'),
        ('START-HERE', '首页', '开始使用'),
        ('Dashboards/数字图书馆', PAGES[2][1], '私人图书馆'),
        ('Dashboards/研究院', PAGES[4][1], '个人研究院'),
        ('Dashboards/项目', PAGES[6][1], '项目工作台'),
        ('Dashboards/生活', '首页', '生活'),
    ]:
        page(old, title, link(new, '打开' + ('首页' if new == '首页' else title)))


def configure(root):
    settings = root / '.obsidian'
    snippet = settings / 'snippets'
    snippet.mkdir(parents=True, exist_ok=True)
    (snippet / 'knowledge-workspace.css').write_bytes(
        (Path(__file__).with_name('knowledge-workspace.css')).read_bytes()
    )

    def write(name, value):
        (settings / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    for name, change in [
        ('app.json', {'defaultViewMode': 'preview', 'propertiesInDocument': 'hidden', 'showInlineTitle': False}),
        ('appearance.json', {'enabledCssSnippets': ['knowledge-workspace']}),
    ]:
        path = settings / name
        obj = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        if name == 'appearance.json':
            change['enabledCssSnippets'] = list(
                dict.fromkeys(obj.get('enabledCssSnippets', []) + change['enabledCssSnippets'])
            )
        obj.update(change)
        write(name, obj)

    write(
        'bookmarks.json',
        {
            'items': [
                dict(type='file', ctime=1795800000000 + i, title=t, path=p + '.md')
                for i, (t, p) in enumerate([('首页', '首页')] + [(t, p) for t, p, _, _ in PAGES])
            ]
        },
    )
    leaf = {
        'id': 'kos-home-leaf',
        'type': 'leaf',
        'state': {'type': 'markdown', 'state': {'file': '首页.md', 'mode': 'preview', 'source': False}, 'title': '首页'},
    }
    write(
        'workspace.json',
        {
            'main': {
                'id': 'kos-main',
                'type': 'split',
                'direction': 'vertical',
                'children': [{'id': 'kos-tabs', 'type': 'tabs', 'children': [leaf]}],
            },
            'active': 'kos-home-leaf',
            'lastOpenFiles': [],
        },
    )
