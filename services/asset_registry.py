"""Local JSON registry for explicitly named files in an isolated synthetic lab."""
import hashlib
import json
import os
import re
import tempfile
import uuid
from pathlib import Path, PureWindowsPath

from services.vault_core import ROOT, Vault, VaultError, check_uuid, now, write_document


def relative(value):
    parts = value.split('/')
    if not value or any(not part or part in ('.', '..') or part.endswith((' ', '.'))
                        or any(ord(c) < 32 or c in '<>:"\\|?*' for c in part)
                        or PureWindowsPath(part).is_reserved() for part in parts):
        raise VaultError('请选择安全的相对路径，分隔符为 /。')
    return value


def publish(path, data, *, exclusive=False):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        scratch = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close()
            scratch.unlink(missing_ok=True)
            raise
    try:
        if exclusive:
            os.link(scratch, path)
        else:
            os.replace(scratch, path)
    finally:
        scratch.unlink(missing_ok=True)


def save_json(path, data):
    publish(path, (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))


class AssetRegistry:
    def __init__(self, vault):
        self.vault = Vault(vault, allowed_roots=[ROOT / 'sandbox'])
        self.data = self.vault.path('System/asset_registry.json')
        self.mapping = self.vault.path('System/roots.local.json')

    def load(self):
        if self.data.exists():
            doc = self.vault.read_json(self.data)
            if doc.get('schema_version') != 1:
                raise VaultError('资产登记版本无法识别。')
            return doc
        return {'schema_version': 1, 'works': {}, 'assets': {}, 'locations': []}

    def roots(self):
        return self.vault.read_json(self.mapping) if self.mapping.exists() else {}

    def bind_root(self, root_id, subfolder):
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', root_id):
            raise VaultError('逻辑根名称无效。')
        with self.vault.locked():
            path = self.vault.path('SyntheticAssets/' + relative(subfolder))
            if not path.is_dir():
                raise VaultError('请先创建合成资料根目录。')
            roots = self.roots()
            roots[root_id] = subfolder
            save_json(self.mapping, roots)

    def create_work(self, title, creator, kind):
        if not all(x.strip() for x in (title, creator, kind)):
            raise VaultError('请填写题名、创作者和作品类型。')
        with self.vault.locked():
            doc = self.load()
            work_id = str(uuid.uuid4())
            doc['works'][work_id] = {'title': title, 'creator': creator, 'kind': kind}
            save_json(self.data, doc)
            return work_id

    def observe(self, root_id, rel):
        rel = relative(rel)
        subfolder = self.roots().get(root_id)
        if subfolder is None:
            return 'root_offline', None, None
        prefix = 'SyntheticAssets/' + relative(subfolder)
        if not self.vault.path(prefix).is_dir():
            return 'root_offline', None, None
        path = self.vault.path(prefix + '/' + rel)
        if not path.is_file():
            return 'missing', None, None
        digest = hashlib.sha256()
        size = 0
        with path.open('rb') as stream:
            before = os.fstat(stream.fileno())
            if before.st_nlink != 1:
                raise VaultError('只允许登记独立的合成文件。')
            for chunk in iter(lambda: stream.read(65536), b''):
                digest.update(chunk)
                size += len(chunk)
            after = path.stat()
            if (not os.path.samestat(before, after) or before.st_size != size
                    or before.st_mtime_ns != after.st_mtime_ns):
                raise VaultError('文件在核验过程中发生变化，请重新核验。')
        return 'available', digest.hexdigest(), size

    def register(self, work_id, root_id, rel, edition):
        """One explicit registration; never search, move or delete a source."""
        with self.vault.locked():
            doc = self.load()
            if work_id not in doc['works'] or not edition.strip():
                raise VaultError('请选择已有作品，并说明版本。')
            state, digest, size = self.observe(root_id, rel)
            if state != 'available':
                raise VaultError('该合成文件当前不可用。')
            matches = [a for a, meta in doc['assets'].items()
                       if meta['sha256'] == digest and meta['work_id'] == work_id]
            asset_id = matches[0] if matches else str(uuid.uuid4())
            for loc in doc['locations']:
                if loc['root_id'] == root_id and loc['relative_path'].casefold() == rel.casefold():
                    if loc['asset_id'] != asset_id:
                        raise VaultError('该位置已经登记其他内容，请人工核对。')
                    return asset_id
            if not matches:
                doc['assets'][asset_id] = {'work_id': work_id, 'format': Path(rel).suffix.lower(),
                                            'bytes': size, 'sha256': digest, 'edition': edition,
                                            'rights': 'synthetic'}
            doc['locations'].append({'asset_id': asset_id, 'device_id': 'lab-desktop',
                                     'root_id': root_id, 'relative_path': rel,
                                     'availability': state, 'last_verified': now()})
            save_json(self.data, doc)
            return asset_id

    def verify(self, asset_id):
        with self.vault.locked():
            doc = self.load()
            if asset_id not in doc['assets']:
                raise VaultError('资产尚未登记。')
            locations = [loc for loc in doc['locations'] if loc['asset_id'] == asset_id]
            for loc in locations:
                state, digest, _ = self.observe(loc['root_id'], loc['relative_path'])
                loc['availability'] = ('changed' if digest and digest != doc['assets'][asset_id]['sha256']
                                       else state)
                loc['last_verified'] = now()
            save_json(self.data, doc)
            return locations

    def create_source(self, asset_id, filename):
        check_uuid(asset_id)
        if '/' in relative(filename) or not filename.endswith('.md'):
            raise VaultError('请使用单个 Markdown 文件名。')
        with self.vault.locked():
            doc = self.load()
            if asset_id not in doc['assets']:
                raise VaultError('资产尚未登记。')
            meta = {'id': str(uuid.uuid4()), 'schema_version': 1, 'created': now(),
                    'type': 'source', 'domains': [], 'topics': [], 'privacy': 'synthetic',
                    'source_kind': 'synthetic', 'verification': 'unverified',
                    'understanding': 'not_assessed', 'ai_status': 'pending',
                    'source_ref': 'asset:' + asset_id}
            path = self.vault.path('Sources/' + filename)
            document = write_document({'newline': b'\n', 'body': ('# ' + path.stem + '\n').encode()}, meta)
            publish(path, document, exclusive=True)
            return meta['source_ref']
