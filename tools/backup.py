"""Safe local backup and isolated restore with full SHA-256 verification.

Never touches live vaults on restore (refuses any non-empty target directory),
never includes secrets/keys or transient lock files in archives, and verifies
every restored file against BACKUP_MANIFEST.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.vault_core import Vault, VaultError, is_reparse_point, now  # noqa: E402

SKIP_NAMES = {'lab.lock', '.proxy-key', 'Thumbs.db', '.DS_Store'}
SKIP_SUFFIXES = {'.kos-tmp', '.key', '.pem'}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _should_skip(rel_posix: str, path: Path) -> bool:
    name = path.name
    if name in SKIP_NAMES or any(name.endswith(sfx) for sfx in SKIP_SUFFIXES):
        return True
    if '/.git/' in f'/{rel_posix}/' or '/__pycache__/' in f'/{rel_posix}/':
        return True
    return False


def create_backup(vault_path, output_dir=None):
    """Create a SHA-256 verified ZIP snapshot of a Knowledge OS vault."""
    vault = Vault(Path(vault_path))
    dest_dir = Path(output_dir).resolve() if output_dir else (ROOT / 'backups')
    if dest_dir.is_relative_to(vault.root):
        raise VaultError('备份目录不能位于知识库内部，请选择独立目录。')
    dest_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%SZ')
    safe_name = ''.join(c if c.isalnum() or c in ('-', '_') else '_' for c in vault.root.name)
    archive_path = dest_dir / f'KnowledgeOS-Backup-{safe_name}-{stamp}.zip'
    idx = 2
    while archive_path.exists():
        archive_path = dest_dir / f'KnowledgeOS-Backup-{safe_name}-{stamp}-{idx}.zip'
        idx += 1

    manifest_files = {}
    total_bytes = 0
    with vault.locked():
        with zipfile.ZipFile(archive_path, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
            for item in sorted(vault.root.rglob('*')):
                if is_reparse_point(item):
                    continue
                if not item.is_file():
                    continue
                rel = item.relative_to(vault.root).as_posix()
                if _should_skip(rel, item):
                    continue
                data = item.read_bytes()
                manifest_files[rel] = {'sha256': _sha256_bytes(data), 'bytes': len(data)}
                total_bytes += len(data)
                zf.writestr(f'vault/{rel}', data)
            manifest = {
                'format': 'knowledge-os-backup-v1',
                'created_at': now(),
                'vault_name': vault.root.name,
                'vault_mode': getattr(vault, 'mode', 'lab'),
                'instance_id': getattr(vault, 'instance_id', ''),
                'file_count': len(manifest_files),
                'total_bytes': total_bytes,
                'files': manifest_files,
            }
            zf.writestr('BACKUP_MANIFEST.json', json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')

    return {
        'ok': True,
        'archive_path': str(archive_path),
        'archive_name': archive_path.name,
        'vault_name': vault.root.name,
        'vault_mode': getattr(vault, 'mode', 'lab'),
        'file_count': len(manifest_files),
        'total_bytes': total_bytes,
        'archive_bytes': archive_path.stat().st_size,
        'created_at': manifest['created_at'],
    }


def list_backups(backup_dir=None):
    dest_dir = Path(backup_dir).resolve() if backup_dir else (ROOT / 'backups')
    if not dest_dir.is_dir():
        return {'ok': True, 'backup_dir': str(dest_dir), 'items': []}
    items = []
    for zpath in sorted(dest_dir.glob('*.zip'), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            with zipfile.ZipFile(zpath, 'r') as zf:
                manifest = json.loads(zf.read('BACKUP_MANIFEST.json').decode('utf-8'))
            if manifest.get('format') != 'knowledge-os-backup-v1':
                continue
            items.append({
                'archive_name': zpath.name,
                'archive_path': str(zpath),
                'vault_name': manifest.get('vault_name', ''),
                'vault_mode': manifest.get('vault_mode', ''),
                'created_at': manifest.get('created_at', ''),
                'file_count': manifest.get('file_count', 0),
                'total_bytes': manifest.get('total_bytes', 0),
                'archive_bytes': zpath.stat().st_size,
            })
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            continue
    return {'ok': True, 'backup_dir': str(dest_dir), 'items': items}


def restore_backup(archive_path, target_dir):
    """Restore a backup strictly into a new/empty isolated directory and verify every SHA-256."""
    zpath = Path(archive_path).resolve()
    if not zpath.is_file():
        raise VaultError('找不到指定的备份文件。')
    target = Path(target_dir).resolve()
    if target.exists() and any(target.iterdir()):
        raise VaultError('目标目录非空；为防止覆盖现有知识库，恢复只允许写入新的空目录。')

    with zipfile.ZipFile(zpath, 'r') as zf:
        try:
            manifest = json.loads(zf.read('BACKUP_MANIFEST.json').decode('utf-8'))
        except (KeyError, ValueError):
            raise VaultError('备份文件缺少有效清单（BACKUP_MANIFEST.json）。') from None
        if manifest.get('format') != 'knowledge-os-backup-v1':
            raise VaultError('不支持的备份格式版本。')

        expected_files = manifest.get('files') or {}
        # Validate every archive entry path before writing anything
        for rel in expected_files:
            p = Path(rel)
            if p.is_absolute() or '..' in p.parts or '\\' in rel:
                raise VaultError('备份清单包含不安全路径，已拒绝恢复。')

        target.mkdir(parents=True, exist_ok=True)
        verified = 0
        mismatches = []
        for rel, info in expected_files.items():
            entry_name = f'vault/{rel}'
            try:
                data = zf.read(entry_name)
            except KeyError:
                mismatches.append({'file': rel, 'reason': 'missing_in_archive'})
                continue
            actual_sha = _sha256_bytes(data)
            if actual_sha != info.get('sha256') or len(data) != info.get('bytes'):
                mismatches.append({'file': rel, 'reason': 'sha256_mismatch'})
                continue
            out_path = (target / rel).resolve()
            if not out_path.is_relative_to(target):
                raise VaultError('路径越界，已中止恢复。')
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(data)
            # Re-verify written bytes on disk
            disk_sha = _sha256_bytes(out_path.read_bytes())
            if disk_sha != info.get('sha256'):
                mismatches.append({'file': rel, 'reason': 'disk_verify_failed'})
            else:
                verified += 1

    if mismatches:
        raise VaultError(f'恢复校验未通过：{len(mismatches)} 个文件不一致。')

    return {
        'ok': True,
        'archive_path': str(zpath),
        'restored_to': str(target),
        'vault_name': manifest.get('vault_name', ''),
        'vault_mode': manifest.get('vault_mode', ''),
        'verified_files': verified,
        'expected_files': len(expected_files),
        'sha256_verified': True,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description='Knowledge OS 安全本地备份与隔离恢复')
    sub = parser.add_subparsers(dest='command', required=True)

    p = sub.add_parser('create')
    p.add_argument('--vault', required=True)
    p.add_argument('--output-dir', default=None)

    p = sub.add_parser('list')
    p.add_argument('--backup-dir', default=None)

    p = sub.add_parser('restore')
    p.add_argument('--archive', required=True)
    p.add_argument('--target', required=True)

    args = parser.parse_args(argv)
    try:
        if args.command == 'create':
            res = create_backup(args.vault, args.output_dir)
        elif args.command == 'list':
            res = list_backups(args.backup_dir)
        else:
            res = restore_backup(args.archive, args.target)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    except (VaultError, OSError, ValueError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
