"""Private Digital Library MVP (R04 thin-index decoupled architecture).

Large original files (PDF, ebooks, videos, local assets) stay OUTSIDE the vault.
The vault stores:
  - System/asset_registry.json (stable work_id, asset_id, sha256, logical root + relpath)
  - System/roots.local.json (device-local logical root -> directory path; git-ignored)
  - Sources/<title>.md (portable Markdown source card referencing `asset:<asset_id>`,
    never embedding absolute local disk paths)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from urllib.parse import urlparse

from services.vault_core import (MATERIAL_TYPES, READING_STATUSES, VaultError,
                                 atomic_write, check_uuid, is_reparse_point,
                                 now, read_note_bytes, safe_title,
                                 write_document)

MATERIAL_LABELS = {
    'pdf_ebook': 'PDF 与电子书',
    'webpage': '网页与文章',
    'video_course': '视频课程',
    'local_file': '其他本地资料',
}

READING_LABELS = {
    'unread': '待读',
    'reading': '在读',
    'read': '已读',
    'mastered': '精读完成',
}


def _load_registry(vault):
    path = vault.path('System/asset_registry.json')
    if path.exists():
        doc = json.loads(vault.safe_read(path))
        doc.setdefault('schema_version', 1)
        doc.setdefault('works', {})
        doc.setdefault('assets', {})
        doc.setdefault('locations', [])
        return doc, path
    return {'schema_version': 1, 'works': {}, 'assets': {}, 'locations': []}, path


def _load_roots(vault):
    path = vault.path('System/roots.local.json')
    if path.exists():
        try:
            data = json.loads(vault.safe_read(path))
            if isinstance(data, dict):
                return data, path
        except (OSError, ValueError):
            pass
    return {}, path


def _save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))


def _sha256_file(file_path: Path):
    digest = hashlib.sha256()
    size = 0
    with file_path.open('rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _ensure_root_for_dir(roots: dict, folder: Path) -> str:
    resolved = str(folder.resolve())
    for rid, val in roots.items():
        if isinstance(val, dict):
            existing = val.get('path', '')
        else:
            existing = str(val)
        if existing and Path(existing).resolve() == folder.resolve():
            return rid
    slug = re.sub(r'[^A-Za-z0-9_-]+', '_', folder.name).strip('_')[:24] or 'library'
    candidate = f'lib_{slug}'
    idx = 2
    while candidate in roots:
        candidate = f'lib_{slug}_{idx}'
        idx += 1
    roots[candidate] = {'path': resolved, 'added_at': now()}
    return candidate


def _resolve_root_path(vault, root_val):
    if isinstance(root_val, dict):
        raw = root_val.get('path', '')
        if not raw:
            return None
        return Path(raw)
    if isinstance(root_val, str) and root_val:
        p = Path(root_val)
        if p.is_absolute():
            return p
        # Compatibility with synthetic asset_registry.py relative roots under SyntheticAssets/
        cand = vault.root / 'SyntheticAssets' / root_val
        if cand.exists():
            return cand
        return vault.root / root_val
    return None


def _is_url(value: str) -> bool:
    u = urlparse(value.strip())
    return u.scheme in ('http', 'https') and bool(u.netloc)


def register_material(vault, *, title, material_type='pdf_ebook', author='', source_location='',
                      domains=(), topics=(), reading_status='unread', notes='', privacy='private'):
    """Register an external material and create its portable Markdown source card."""
    clean_title = str(title or '').strip()
    if not clean_title or len(clean_title) > 80:
        raise VaultError('资料标题须为 1 到 80 个字符。')
    if material_type not in MATERIAL_TYPES:
        raise VaultError('不支持的资料类型。')
    if reading_status not in READING_STATUSES:
        raise VaultError('不支持的阅读状态。')
    if privacy not in ('private', 'synthetic'):
        raise VaultError('不支持的隐私设置。')

    clean_author = str(author or '').strip()[:80]
    clean_loc = str(source_location or '').strip()
    clean_notes = str(notes or '').strip()

    with vault.locked():
        doc, reg_path = _load_registry(vault)
        roots, roots_path = _load_roots(vault)

        work_id = str(uuid.uuid4())
        asset_id = str(uuid.uuid4())
        source_url = ''
        logical_display = '未登记原件位置'
        availability = 'virtual'
        digest = ''
        size = 0
        ext = ''

        if clean_loc:
            if _is_url(clean_loc):
                source_url = clean_loc
                logical_display = clean_loc
                availability = 'url'
                ext = '.url'
                doc['locations'].append({
                    'asset_id': asset_id,
                    'device_id': 'local-desktop',
                    'root_id': 'web',
                    'relative_path': clean_loc,
                    'availability': 'url',
                    'last_verified': now(),
                })
            else:
                local_path = Path(clean_loc).expanduser()
                if is_reparse_point(local_path):
                    raise VaultError('不支持通过符号链接登记资料，请选择真实文件位置。')
                if not local_path.is_file():
                    raise VaultError('找不到指定的本地文件，请检查路径是否正确。')
                resolved_file = local_path.resolve()
                digest, size = _sha256_file(resolved_file)
                ext = resolved_file.suffix.lower()
                root_id = _ensure_root_for_dir(roots, resolved_file.parent)
                rel_name = resolved_file.name
                logical_display = f'{{{root_id}}}/{rel_name}'
                availability = 'available'
                doc['locations'].append({
                    'asset_id': asset_id,
                    'device_id': 'local-desktop',
                    'root_id': root_id,
                    'relative_path': rel_name,
                    'availability': 'available',
                    'last_verified': now(),
                })
                _save_json(roots_path, roots)

        doc['works'][work_id] = {
            'title': clean_title,
            'creator': clean_author or '未署名',
            'kind': material_type,
            'created_at': now(),
        }
        doc['assets'][asset_id] = {
            'work_id': work_id,
            'format': ext,
            'bytes': size,
            'sha256': digest,
            'edition': '手动登记',
            'material_type': material_type,
            'source_url': source_url,
            'rights': privacy,
            'created_at': now(),
        }
        _save_json(reg_path, doc)

    # Build clean portable Markdown source card (never embedding raw local absolute paths!)
    mat_label = MATERIAL_LABELS.get(material_type, '资料')
    read_label = READING_LABELS.get(reading_status, '待读')
    lines = [
        f'# {clean_title}',
        '',
        f'- **资料类型**：{mat_label}',
        f'- **作者 / 来源**：{clean_author or "待补充"}',
        f'- **阅读状态**：{read_label}',
        f'- **逻辑位置**：`{logical_display}`',
        '',
        '## 阅读笔记与摘录',
        '',
        clean_notes or '在此记录你的阅读摘录、页码或时间戳锚点，以及个人理解。',
        '',
    ]
    extra = {
        'source_ref': 'asset:' + asset_id,
        'material_type': material_type,
        'reading_status': reading_status,
        'author': clean_author,
    }
    if source_url:
        extra['source_url'] = source_url

    created = vault.create_note(
        clean_title,
        '\n'.join(lines),
        kind='source',
        domains=domains,
        topics=topics,
        privacy=privacy,
        folder='Sources',
        extra_meta=extra,
    )
    return {
        'ok': True,
        'note_id': created['note_id'],
        'path': created['path'],
        'title': clean_title,
        'work_id': work_id,
        'asset_id': asset_id,
        'availability': availability,
        'logical_location': logical_display,
    }


def resolve_material(vault, *, note_id=None, asset_id=None):
    """Resolve a registered source card or asset_id to a local file path or URL."""
    doc, _ = _load_registry(vault)
    roots, _ = _load_roots(vault)
    source_url = ''

    if note_id:
        note = vault.find(note_id, include_archived=True)
        meta = note['meta']
        source_url = str(meta.get('source_url') or '').strip()
        ref = str(meta.get('source_ref') or '').strip()
        if ref.startswith('asset:'):
            asset_id = ref.split(':', 1)[1].strip()
        elif not asset_id and source_url and _is_url(source_url):
            return {'ok': True, 'kind': 'url', 'url': source_url, 'availability': 'url'}

    if not asset_id:
        if source_url and _is_url(source_url):
            return {'ok': True, 'kind': 'url', 'url': source_url, 'availability': 'url'}
        return {'ok': True, 'kind': 'unavailable', 'availability': 'virtual', 'reason': '该来源卡未绑定本地文件或网址。'}

    asset = doc['assets'].get(asset_id)
    if not asset:
        if source_url and _is_url(source_url):
            return {'ok': True, 'kind': 'url', 'url': source_url, 'availability': 'url'}
        return {'ok': True, 'kind': 'unavailable', 'availability': 'virtual', 'reason': '该资产为演示虚拟记录，本机未绑定原始文件。'}

    if asset.get('source_url') and _is_url(asset['source_url']):
        return {'ok': True, 'kind': 'url', 'url': asset['source_url'], 'availability': 'url', 'asset_id': asset_id}

    locs = [loc for loc in doc.get('locations', []) if loc.get('asset_id') == asset_id]
    for loc in reversed(locs):
        rid = loc.get('root_id', '')
        rel = loc.get('relative_path', '')
        if rid == 'web' and _is_url(rel):
            return {'ok': True, 'kind': 'url', 'url': rel, 'availability': 'url', 'asset_id': asset_id}
        root_val = roots.get(rid)
        root_dir = _resolve_root_path(vault, root_val)
        if root_dir is None or not root_dir.is_dir():
            continue
        if Path(rel).is_absolute() or '..' in Path(rel).parts:
            continue
        candidate = (root_dir / rel).resolve()
        try:
            if not candidate.is_relative_to(root_dir.resolve()):
                continue
        except ValueError:
            continue
        if is_reparse_point(root_dir / rel):
            continue
        if candidate.is_file():
            return {'ok': True, 'kind': 'file', 'path': str(candidate), 'availability': 'available',
                    'asset_id': asset_id, 'logical_location': f'{{{rid}}}/{rel}'}

    return {'ok': True, 'kind': 'unavailable', 'availability': 'missing',
            'asset_id': asset_id, 'reason': '原件路径当前离线或已被移动，可继续阅读本卡摘录。'}


def list_materials(vault, *, material_type=None, reading_status=None, query=None):
    """List all source cards in Sources/ with live material metadata and availability."""
    doc, _ = _load_registry(vault)
    domain_map = {d['id']: d['label'] for d in vault.registry['domains']}
    topic_map = {t['id']: t['label'] for t in vault.registry['approved_topics']}
    needle = re.sub(r'\s+', '', str(query or '')).casefold()
    items = []
    for note_id, path in vault._index_by_id(('Sources',)).items():
        try:
            note = read_note_bytes(vault.read_bytes(path), path)
        except VaultError:
            continue
        meta = note['meta']
        mtype = meta.get('material_type') or 'local_file'
        rstatus = meta.get('reading_status') or 'unread'
        if material_type and mtype != material_type:
            continue
        if reading_status and rstatus != reading_status:
            continue
        title = safe_title(note)
        author = str(meta.get('author') or '')
        body = note['body'].decode('utf-8', errors='replace')
        if needle:
            hay = re.sub(r'\s+', '', title + author + body).casefold()
            if needle not in hay:
                continue
        ref = str(meta.get('source_ref') or '')
        asset_id = ref.split(':', 1)[1].strip() if ref.startswith('asset:') else ''
        resolved = resolve_material(vault, note_id=note_id, asset_id=asset_id or None)
        asset = doc['assets'].get(asset_id) if asset_id else None
        items.append({
            'note_id': note_id,
            'path': path.relative_to(vault.root).as_posix(),
            'title': title,
            'author': author or ((doc['works'].get(asset['work_id'], {}) if asset else {}).get('creator') or ''),
            'material_type': mtype,
            'material_label': MATERIAL_LABELS.get(mtype, '其他本地资料'),
            'reading_status': rstatus,
            'reading_label': READING_LABELS.get(rstatus, '待读'),
            'domains': [{'id': d, 'label': domain_map.get(d, d)} for d in (meta.get('domains') or [])],
            'topics': [{'id': t, 'label': topic_map.get(t, t)} for t in (meta.get('topics') or [])],
            'related_count': len(meta.get('related') or []),
            'availability': resolved.get('availability', 'virtual'),
            'can_open': resolved.get('kind') in ('file', 'url'),
            'open_kind': resolved.get('kind', 'unavailable'),
            'created': meta.get('created', ''),
            'excerpt': body.strip()[:160],
        })
    items.sort(key=lambda x: x.get('created', ''), reverse=True)
    return {'ok': True, 'count': len(items), 'items': items,
            'material_types': MATERIAL_LABELS, 'reading_statuses': READING_LABELS}
