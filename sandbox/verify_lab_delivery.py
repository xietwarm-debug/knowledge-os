"""Verify the actual Phase 1 deliverable and an isolated ZIP restoration.

F12: semantic checks, not just byte equality. Counts receipts by status,
validates IDs/vocabulary/links/receipt consistency on the restored copy.
"""
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
VAULT = ROOT / 'Knowledge-OS-Lab'


def manifest(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def semantic_checks(vault_root):
    """Run on the restored copy: identity, vocabulary, links and receipts agree."""
    from services.vault_core import Vault, VaultError, RELATIONS, read_note_bytes
    v = Vault(vault_root)
    ids = {}
    for directory in ('Inbox', 'Notes', 'Sources'):
        for p in (vault_root / directory).glob('*.md'):
            n = read_note_bytes(v.read_bytes(p), p)
            if isinstance(n['meta'].get('id'), str):
                ids[n['meta']['id']] = n
    problems = []
    topic_ids = {t['id'] for t in v.registry['approved_topics']}
    domain_ids = {d['id'] for d in v.registry['domains']}
    for nid, n in ids.items():
        if not set(n['meta']['domains']) <= domain_ids:
            problems.append(f'{nid}: unknown domain')
        if not set(n['meta']['topics']) <= topic_ids:
            problems.append(f'{nid}: unknown topic')
        for link in n['meta'].get('related', []):
            # R4: a published link must resolve to a real vault file.
            try:
                resolved = v.resolve_link(link)
            except VaultError as exc:
                problems.append(f'{nid}: link does not resolve ({exc})')
                continue
            if not resolved.exists():
                problems.append(f'{nid}: link target missing on disk')
    receipts = {}
    revoked_approvals = set()
    for p in (vault_root / 'Receipts').glob('*.json'):
        try:
            r = json.loads(p.read_text(encoding='utf-8'))
        except ValueError:
            problems.append(f'{p.name}: corrupt receipt'); continue
        receipts[r.get('receipt_id')] = r
        if r.get('action') == 'revoke' and r.get('status') == 'applied':
            revoked_approvals.add(r.get('revokes'))
    for rid, r in receipts.items():
        if r.get('status') == 'applied' and r.get('action') != 'revoke':
            if rid in revoked_approvals:
                continue   # superseded by a later revoke event: append-only history
            n = ids.get(r['note_id'])
            if not n or n['meta'].get('review_ref') != rid:
                problems.append(f'{p.name}: applied but note does not point to it')
        if r.get('action') == 'revoke' and r.get('status') == 'applied':
            n = ids.get(r['note_id'])
            if n and n['meta'].get('review_ref'):
                problems.append(f'{p.name}: revoke applied but note still approved')
    return {'notes_with_id': len(ids), 'receipts_by_status': {s: sum(1 for r in receipts.values() if r.get('status') == s)
            for s in ('applied', 'pending', 'stale')}, 'problems': problems}


def main():
    expected = manifest(VAULT)
    assert 'START-HERE.md' in expected and 'System/taxonomy.json' in expected
    assert 'System/EXPERIMENT.json' in expected
    assert sum('![[Bases/D' in p.read_text(encoding='utf-8') for p in (VAULT / 'World').glob('*.md')) == 12
    local = semantic_checks(VAULT)
    assert not local['problems'], local['problems']
    with TemporaryDirectory(dir=ROOT / 'sandbox') as temporary:
        work = Path(temporary)
        archive = work / 'lab.zip'
        with ZipFile(archive, 'w') as output:
            for name in expected:
                output.write(VAULT / name, name)
        restored = work / 'Knowledge-OS-Lab'
        with ZipFile(archive) as source:
            source.extractall(restored)
        actual = manifest(restored)
        assert actual == expected, 'byte-level mismatch after restore'
        remote = semantic_checks(restored)
        assert not remote['problems'], remote['problems']
        print(json.dumps({'vault_files': len(expected), 'world_domains': 12,
                          'receipts_by_status': local['receipts_by_status'],
                          'semantic_checks': 'passed on live and restored copy',
                          'zip_restore_sha256_equal': True,
                          'obsidian_gui_verified': False, 'mobile_sync_verified': False}, indent=2))


if __name__ == '__main__':
    main()
