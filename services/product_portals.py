"""Chinese navigation for bundled synthetic vaults. No note or receipt migrations."""
import json
from pathlib import Path

PAGES = (
    ('灵感宇宙', 'Dashboards/灵感宇宙', '回看随手记下的念头，沿时间线找回灵感。', '灵感宇宙'),
    ('世界地图', 'World/世界地图', '从十二个领域进入同一张知识地图。', '世界地图'),
    ('私人图书馆', 'Dashboards/私人图书馆', '查阅阅读笔记，回到资料的原始出处。', '数字图书馆'),
    ('第二大脑', 'Dashboards/第二大脑', '用自己的话解释概念，串起相关知识。', '第二大脑'),
    ('个人研究院', 'Dashboards/个人研究院', '整理研究问题，追踪证据与反例。', '研究院'),
    ('学习中心', 'Dashboards/学习中心', '从一个待解问题开始今天的学习。', '学习中心'),
    ('项目工作台', 'Dashboards/项目工作台', '记录进行中的工作和下一步行动。', None),
    ('系统设置', 'Dashboards/系统设置', '了解本地保存、模型状态与使用方式。', None),
)
DOMAINS = ('自然与技术', '生态与生产', '社会与制度', '心智与文化')


def write_portals(root, domain_names):
    def page(path, title, body, style='kos-portal'):
        target = root / (path + '.md')
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_text(f'---\nsource_kind: synthetic\nprivacy: synthetic\ncssclasses: [{style}]\n---\n# {title}\n\n{body}\n', encoding='utf-8')

    def link(path, label):
        return f'[[{path}|{label}]]'

    def embed(base):
        return f'![[Bases/{base}.base]]'

    def tile(label, path, description):
        return f'- {link(path, label)} — {description}'

    actions = '```kos-actions\n\n```'
    home = link('首页', '返回首页')
    nav = '\n'.join(tile(title, path, desc) for title, path, desc, _ in PAGES)
    page('首页', '知识工作台', '## 此刻的想法\n\n' + actions +
         '\n\n## 我的空间\n\n' + nav +
         '\n\n## 待我确认\n\n' + link('Dashboards/审核中心', '进入审核中心') +
         ' · 阅读建议，决定哪些联系值得保留。', 'kos-home')
    for title, path, desc, base in PAGES:
        parts = [home, desc]
        if title == '世界地图':
            for index, section in enumerate(DOMAINS):
                names = domain_names[index * 3:index * 3 + 3]
                links = [f'- {link(f"World/{name}", name)}' for i, name in enumerate(names, index * 3 + 1)]
                parts += ['## ' + section, '\n'.join(links)]
            parts.append('## 已归类的笔记')
        if title == '系统设置':
            parts += ['## 记录与隐私', '新写下的内容默认私密，记录、搜索和浏览都可以离线使用。',
                      '## 分类与审核', '本地规则可以给出分类建议。未连接模型时，模型分类不可用。请在审核中心确认每一项建议。',
                      '## 开始使用', actions]
        if title == '项目工作台':
            parts += ['## 下一步行动', '- [ ] 写下当前项目最值得推进的一件事', '## 项目笔记', '编辑本页，用双向链接关联项目资料。']
        if title == '灵感宇宙':
            parts.append(actions)
        if base:
            parts.append(embed(base))
        page(path, title, '\n\n'.join(parts), 'kos-map' if title == '世界地图' else 'kos-portal')
    page('Dashboards/审核中心', '审核中心', f'{home}\n\n阅读原文和分类建议，确认后再应用到笔记。\n\n{actions}\n\n{embed("审核队列")}')
    for old, new, title in [('HOME', '首页', '首页'), ('START-HERE', '首页', '开始使用'),
                            ('Dashboards/数字图书馆', PAGES[2][1], '私人图书馆'),
                            ('Dashboards/研究院', PAGES[4][1], '个人研究院'),
                            ('Dashboards/项目', PAGES[6][1], '项目工作台'), ('Dashboards/生活', '首页', '生活')]:
        page(old, title, link(new, '打开' + ('首页' if new == '首页' else title)))


def configure(root):
    settings = root / '.obsidian'
    snippet = settings / 'snippets'
    snippet.mkdir(parents=True, exist_ok=True)
    (snippet / 'knowledge-workspace.css').write_bytes((Path(__file__).with_name('knowledge-workspace.css')).read_bytes())
    def write(name, value):
        (settings / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for name, change in [('app.json', {'defaultViewMode': 'preview', 'propertiesInDocument': 'hidden', 'showInlineTitle': False}),
                         ('appearance.json', {'enabledCssSnippets': ['knowledge-workspace']})]:
        path = settings / name
        obj = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        if name == 'appearance.json':
            change['enabledCssSnippets'] = list(dict.fromkeys(obj.get('enabledCssSnippets', []) + change['enabledCssSnippets']))
        obj.update(change)
        write(name, obj)
    write('bookmarks.json', {'items': [dict(type='file', ctime=1795800000000, title=t, path=p+'.md') for t,p in [('首页','首页')] + [(t,p) for t,p,_,_ in PAGES]]})
    leaf = {'id':'kos-home-leaf','type':'leaf','state':{'type':'markdown','state':{'file':'首页.md','mode':'preview','source':False},'title':'首页'}}
    write('workspace.json', {'main':{'id':'kos-main','type':'split','direction':'vertical','children':[{'id':'kos-tabs','type':'tabs','children':[leaf]}]}, 'active':'kos-home-leaf', 'lastOpenFiles':[]})
