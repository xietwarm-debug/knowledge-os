"""Independent synthetic probes; JSON observations, assertions for baseline invariants."""
import json
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from services import vault_core as c


def probe(latest=False, size=3):
    with tempfile.TemporaryDirectory(dir=ROOT / 'docs/audit') as tmp:
        root = Path(tmp) / 'Knowledge-OS-Lab'
        shutil.copytree(ROOT / 'vault-lab-template', root)
        v = c.Vault(root)
        nid = v.capture('independent synthetic original', 'synthetic')
        proposal = v.propose(nid)
        note = v.find(nid)['path']
        atomic = c.atomic_write
        def stop(path, data, expected=None):
            if Path(path) == note:
                raise OSError('injected before note')
            return atomic(path, data, expected)
        with patch.object(c, 'atomic_write', stop):
            try:
                v.approve(nid, proposal_id=proposal['proposal_id'])
            except OSError:
                pass
        jp = v.active_journal_files()[0]
        journal = c.Journal.load(jp)
        entry = v.conflict_root() / journal['journal_id']
        current = b'independent user current version'
        note.write_bytes(current)
        wanted = b'independent latest racing editor version' if latest else current
        if latest:
            v.recover()
        write = Path.write_bytes
        hits = []
        def broken(path, data):
            if path.name.startswith('.staging-') and data == wanted:
                hits.append(True)
                write(path, data[:size])
                raise OSError('injected staging interruption')
            return write(path, data)
        def racing(path, data, expected=None):
            if Path(path) == note:
                note.write_bytes(wanted)
            return atomic(path, data, expected)
        with patch.object(Path, 'write_bytes', broken):
            if latest:
                with patch.object(c, 'atomic_write', racing):
                    try:
                        v.resolve_conflict(journal['journal_id'], 'original')
                    except c.VaultError:
                        pass
            else:
                v.recover()
        assert hits and note.read_bytes() == wanted
        active_after_failure = jp.exists()
        for _ in range(3):
            v.recover()
        meta = json.loads((entry / 'meta.json').read_text(encoding='utf-8'))
        assert all(c.sha((entry / o['file']).read_bytes()) == o['sha'] for o in meta['observations'])
        recorded = any(o['sha'] == c.sha(wanted) for o in meta['observations'])
        retry_error = None
        if latest:
            try:
                v.resolve_conflict(journal['journal_id'], 'original')
            except c.VaultError as exc:
                retry_error = str(exc)
        print(json.dumps(dict(latest=latest, partial_bytes=size, injection_hits=len(hits),
                              note_preserved=note.read_bytes() == wanted,
                              active_after_failure=active_after_failure,
                              latest_recorded_after_three_recovers=recorded,
                              explicit_retry_error=retry_error)))


if __name__ == '__main__':
    for latest in (False, True):
        for size in (0, 3):
            probe(latest, size)
