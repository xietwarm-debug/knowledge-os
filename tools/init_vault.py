"""One-click initializer and environment detector for Knowledge OS V0.2.

Creates an isolated Personal Knowledge Vault (default: local-vault/Knowledge-OS-Personal,
ignored by Git) without touching any existing user formal Obsidian vault.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.lab_bases import write_bases  # noqa: E402
from services.lab_content import DOMAIN_NAMES, note_id  # noqa: E402
from services.product_portals import configure, write_portals  # noqa: E402
from services.vault_core import VaultError, now  # noqa: E402
from tools.install_plugin import install as install_plugin  # noqa: E402

DEFAULT_PERSONAL_VAULT = ROOT / 'local-vault' / 'Knowledge-OS-Personal'

PERSONAL_TEMPLATES = [
    ('idea', '灵感模板', '随手记下一个想法、观察或创意。标题可留空，稍后再整理。\n'),
    ('idea', '小知识模板', '记一条值得记住的小知识或生活/专业观察。\n\n## 出处或背景\n\n（可选，分类不代表已核实）\n'),
    ('question', '提问模板', '## 我想弄明白的问题\n\n\n## 当前的初步猜测\n\n\n## 相关资料与线索\n\n'),
    ('concept', '概念模板', '## 用自己的话解释\n\n\n## 适用边界与反例\n\n\n## 关联问题与资料\n\n'),
    ('source', '来源模板', '精读外部书籍、论文、网页或课程后填写。大文件保留在库外，这里只记录摘录与思考。\n\n## 核心摘录（附页码/时间戳）\n\n\n## 我的理解与启发\n\n'),
    ('research', '研究模板', '## 研究问题\n\n\n## 核心假设\n\n\n## 支持证据\n\n\n## 反证与质疑\n\n\n## 阶段结论与下一步\n\n'),
    ('concept', '项目模板', '## 项目目标\n\n\n## 相关知识与资料\n\n- 用双向链接关联已有概念、研究或资料卡\n\n## 关键决策记录\n\n\n## 待办事项\n\n- [ ] 明确当前最值得推进的一步\n'),
]


def detect_python():
    """Find a real Python 3.10+ executable (avoiding WindowsApps store stubs)."""
    candidates = [sys.executable]
    for name in ('python', 'python3'):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    if os.name == 'nt':
        local = Path(os.environ.get('LOCALAPPDATA', ''))
        roaming = Path(os.environ.get('APPDATA', ''))
        for pattern in (
            Path('C:/Python314/python.exe'),
            Path('C:/Python313/python.exe'),
            Path('C:/Python312/python.exe'),
            Path('C:/Python311/python.exe'),
            local / 'Programs' / 'Python' / 'Python312' / 'python.exe',
            local / 'Programs' / 'Python' / 'Python313' / 'python.exe',
            local / 'Programs' / 'Python' / 'Python311' / 'python.exe',
        ):
            candidates.append(str(pattern))
        uv_dir = roaming / 'uv' / 'python'
        if uv_dir.is_dir():
            for p in sorted(uv_dir.glob('*/python.exe'), reverse=True):
                candidates.append(str(p))

    seen = set()
    for raw in candidates:
        if not raw:
            continue
        p = Path(raw)
        low = str(p).lower()
        if low in seen or 'windowsapps' in low:
            continue
        seen.add(low)
        if not p.is_file():
            continue
        try:
            proc = subprocess.run([str(p), '-c', 'import sys; print(sys.version_info >= (3, 10))'],
                                  capture_output=True, text=True, timeout=6)
            if proc.returncode == 0 and 'True' in proc.stdout:
                return str(p)
        except OSError:
            continue
    return sys.executable or 'python'


def detect_obsidian():
    """Locate Obsidian desktop executable on Windows/macOS/Linux."""
    for name in ('obsidian', 'Obsidian'):
        found = shutil.which(name)
        if found:
            return found
    if os.name == 'nt':
        local = Path(os.environ.get('LOCALAPPDATA', ''))
        for p in (
            Path('D:/app/obsidian/Obsidian.exe'),
            local / 'Programs' / 'obsidian' / 'Obsidian.exe',
            local / 'Obsidian' / 'Obsidian.exe',
            Path('C:/Program Files/Obsidian/Obsidian.exe'),
        ):
            if p.is_file():
                return str(p)
        # Also inspect PATH entries for Obsidian.exe
        for entry in os.environ.get('PATH', '').split(os.pathsep):
            if not entry:
                continue
            cand = Path(entry) / 'Obsidian.exe'
            if cand.is_file():
                return str(cand)
    return None


def detect_environment():
    py_path = detect_python()
    obs_path = detect_obsidian()
    bridge_ok = (ROOT / 'tools' / 'bridge.py').is_file()
    models_cfg = ROOT / 'config' / 'models.local.json'
    return {
        'ok': True,
        'engine_root': str(ROOT),
        'bridge_available': bridge_ok,
        'python_path': py_path,
        'python_version': sys.version.split()[0],
        'obsidian_path': obs_path,
        'obsidian_found': bool(obs_path),
        'personal_vault_default': str(DEFAULT_PERSONAL_VAULT),
        'personal_vault_exists': (DEFAULT_PERSONAL_VAULT / 'System' / 'VAULT_MANIFEST.json').is_file(),
        'demo_vault_path': str(ROOT / 'Knowledge-OS-Lab'),
        'demo_vault_exists': (ROOT / 'Knowledge-OS-Lab' / 'System' / 'EXPERIMENT.json').is_file(),
        'model_config_exists': models_cfg.is_file(),
    }


def write_plugin_runtime_config(vault_path: Path, *, python_path=None, engine_root=None, default_privacy='private'):
    """Configure plugin data.json with auto-detected pythonPath & engineRoot."""
    data_path = vault_path / '.obsidian' / 'plugins' / 'knowledge-os' / 'data.json'
    data_path.parent.mkdir(parents=True, exist_ok=True)
    current = {}
    if data_path.is_file():
        try:
            current = json.loads(data_path.read_text(encoding='utf-8'))
        except ValueError:
            current = {}
    current.setdefault('autoOpenReview', False)
    current.setdefault('homeOpened', False)
    current['defaultPrivacy'] = default_privacy
    current['engineRoot'] = str(engine_root or ROOT)
    current['pythonPath'] = str(python_path or detect_python())
    data_path.write_text(json.dumps(current, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return data_path


def write_domain_pages(destination: Path, registry: dict, *, privacy='private', source_kind='personal'):
    world_dir = destination / 'World'
    world_dir.mkdir(parents=True, exist_ok=True)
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
source_kind: {source_kind}
verification: unverified
understanding: not_assessed
ai_status: approved
privacy: {privacy}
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
        (world_dir / f'{name}.md').write_text(content, encoding='utf-8')


def write_templates(destination: Path):
    tpl_dir = destination / 'System' / 'Templates'
    tpl_dir.mkdir(parents=True, exist_ok=True)
    for kind, label, body in PERSONAL_TEMPLATES:
        role_line = 'workspace_role: project\nproject_status: active\n' if label == '项目模板' else ''
        (tpl_dir / f'{label}.md').write_text(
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
{body}''',
            encoding='utf-8',
        )


def init_personal_vault(target_dir=None, *, python_path=None):
    """Initialize a brand-new, clean, isolated Personal Knowledge OS V0.2 vault."""
    destination = Path(target_dir).resolve() if target_dir else DEFAULT_PERSONAL_VAULT.resolve()
    if destination.exists() and any(destination.iterdir()):
        raise VaultError(f'目标目录非空（{destination}），为保护已有资料已拒绝覆盖。请选择空目录或新目录名。')

    destination.mkdir(parents=True, exist_ok=True)
    obsidian = destination / '.obsidian'
    obsidian.mkdir(exist_ok=True)
    configs = {
        'app.json': {
            'alwaysUpdateLinks': True,
            'newFileLocation': 'folder',
            'newFileFolderPath': 'Inbox',
            'attachmentFolderPath': 'Attachments',
            'showUnsupportedFiles': False,
            'promptDelete': True,
        },
        'core-plugins.json': {
            'file-explorer': True, 'global-search': True, 'switcher': True, 'graph': True,
            'backlink': True, 'outgoing-link': True, 'tag-pane': True, 'properties': True,
            'page-preview': True, 'templates': True, 'note-composer': True, 'command-palette': True,
            'editor-status': True, 'markdown-importer': False, 'word-count': True,
            'file-recovery': True, 'bases': True, 'bookmarks': True,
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

    registry = json.loads((ROOT / 'config' / 'taxonomy_registry.v1.json').read_text(encoding='utf-8'))
    (destination / 'System' / 'taxonomy.json').write_text(
        json.dumps(registry, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    write_bases(destination, registry)
    write_domain_pages(destination, registry, privacy='private', source_kind='personal')
    write_templates(destination)
    write_portals(destination, DOMAIN_NAMES, mode='personal')
    configure(destination)
    install_plugin(destination)
    py_exe = python_path or detect_python()
    write_plugin_runtime_config(destination, python_path=py_exe, engine_root=ROOT, default_privacy='private')

    manifest = {
        'product': 'knowledge-os',
        'version': '0.2',
        'mode': 'personal',
        'managed_by_knowledge_os': True,
        'synthetic_only': False,
        'allow_remote_private': False,
        'instance_id': str(uuid.uuid4()),
        'created_at': now(),
        'schema_version': 1,
        'vocab_version': registry['vocab_version'],
    }
    (destination / 'System' / 'VAULT_MANIFEST.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    return {
        'ok': True,
        'status': 'initialized',
        'mode': 'personal',
        'vault_path': str(destination),
        'instance_id': manifest['instance_id'],
        'python_path': py_exe,
        'engine_root': str(ROOT),
        'domains': len(registry['domains']),
        'topics': len(registry['approved_topics']),
    }


def open_in_obsidian(vault_path: Path):
    """Open the given vault straight to 首页.md if registered, else open chooser."""
    vault = Path(vault_path).resolve()
    if not (vault / '首页.md').is_file():
        raise VaultError('该目录不是完整的 Knowledge OS 知识库（缺少 首页.md）。')
    # Ensure plugin config points to current engine & python before opening
    is_personal = (vault / 'System' / 'VAULT_MANIFEST.json').is_file()
    write_plugin_runtime_config(vault, default_privacy='private' if is_personal else 'private')

    if os.name == 'nt':
        appdata = Path(os.environ.get('APPDATA', ''))
        settings = appdata / 'obsidian' / 'obsidian.json'
        known = False
        if settings.is_file():
            try:
                entries = json.loads(settings.read_text(encoding='utf-8')).get('vaults', {})
                known = any(Path(entry.get('path', '')).resolve() == vault for entry in entries.values() if entry.get('path'))
            except (OSError, ValueError):
                known = False
        if known:
            os.startfile('obsidian://open?' + urlencode({'path': str(vault / '首页.md')}))
            return {'ok': True, 'opened': 'direct', 'vault_path': str(vault)}
        os.startfile('obsidian://choose-vault')
        return {'ok': True, 'opened': 'choose_vault', 'vault_path': str(vault)}
    return {'ok': False, 'error': '仅支持 Windows 桌面直接拉起 Obsidian。'}


def main(argv=None):
    parser = argparse.ArgumentParser(description='Knowledge OS V0.2 个人知识库初始化与环境检测')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('detect')
    p = sub.add_parser('init-personal')
    p.add_argument('--target', default=None, help='目标空目录（默认 local-vault/Knowledge-OS-Personal）')
    p.add_argument('--python', default=None, help='指定 Python 可执行文件路径')
    p = sub.add_parser('open')
    p.add_argument('--vault', default=None)

    args = parser.parse_args(argv)
    try:
        if args.command == 'detect':
            res = detect_environment()
        elif args.command == 'init-personal':
            res = init_personal_vault(args.target, python_path=args.python)
        else:
            target = Path(args.vault) if args.vault else (
                DEFAULT_PERSONAL_VAULT if (DEFAULT_PERSONAL_VAULT / '首页.md').is_file()
                else ROOT / 'Knowledge-OS-Lab')
            res = open_in_obsidian(target)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    except (VaultError, OSError, ValueError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
