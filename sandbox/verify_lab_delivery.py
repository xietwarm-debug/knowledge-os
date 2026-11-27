"""Verify actual Phase 1 deliverable and an isolated ZIP restoration, no external data."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
VAULT = ROOT / 'Knowledge-OS-Lab'


def manifest(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def main():
    expected = manifest(VAULT)
    assert 'START-HERE.md' in expected and 'System/taxonomy.json' in expected
    assert len(list((VAULT/'World').glob('D*.md'))) == 12
    assert len(list((VAULT/'Receipts').glob('*.json'))) >= 1
    with TemporaryDirectory(dir=ROOT/'sandbox') as temporary:
        work = Path(temporary)
        archive = work/'lab.zip'
        with ZipFile(archive, 'w') as output:
            for name, _ in expected.items():
                output.write(VAULT/name, name)
        restored = work/'Knowledge-OS-Lab'
        with ZipFile(archive) as source:
            source.extractall(restored)
        actual = manifest(restored)
        assert actual == expected
        print(json.dumps({'vault_files': len(expected), 'world_domains': 12,
                          'approved_receipts': len(list((VAULT/'Receipts').glob('*.json'))),
                          'zip_restore_sha256_equal': True, 'obsidian_gui_verified': False,
                          'mobile_sync_verified': False}, indent=2))


if __name__ == '__main__':
    main()
