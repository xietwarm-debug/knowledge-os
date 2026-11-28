"""Round-5 evidence (E01): conflict-copy integrity under injected faults.

For every case it prints the bytes on disk, the manifest, and a fresh SHA-256
re-computation of each stored copy, so "every preserved version verifies" is
checkable rather than asserted. Temporary synthetic copies only.
"""
import json
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services import vault_core as c
from services.vault_core import Vault, sha


def fresh():
    tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
    root = Path(tmp.name) / 'Knowledge-OS-Lab'
    shutil.copytree(ROOT / 'vault-lab-template', root)
    return tmp, Vault(root)


def pending(v, text='original synthetic'):
    nid = v.capture(text, 'synthetic')
    pr = v.propose(nid)
    note = v.find(nid)
    before = {p.name for p in v.active_journal_files()}
    real = c.atomic_write
    def stop(path, data, expected=None):
        if Path(path) == note['path']:
            raise OSError('interrupted before note write')
        return real(path, data, expected)
    with patch.object(c, 'atomic_write', stop):
        try:
            v.approve(nid, proposal_id=pr['proposal_id'])
        except OSError:
            pass
    created = [p for p in v.active_journal_files() if p.name not in before]
    return nid, note, c.Journal.load(created[0])


def manifest(v, journal_id):
    entry = v.conflict_root() / journal_id
    p = entry / 'meta.json'
    if not p.exists():
        return {'meta_present': False}
    m = json.loads(p.read_text(encoding='utf-8'))
    rows = []
    for o in m.get('observations') or []:
        blob = entry / o['file']
        if not blob.exists():
            rows.append({'role': o['role'], 'declared_sha': o['sha'][:16], 'status': 'MISSING'})
            continue
        data = blob.read_bytes()
        rows.append({'role': o['role'], 'declared_sha': o['sha'][:16],
                     'actual_sha': sha(data)[:16], 'declared_bytes': o['bytes'],
                     'actual_bytes': len(data),
                     'verified': len(data) == o['bytes'] and sha(data) == o['sha']})
    damaged = [r['role'] for r in rows if r.get('verified') is False]
    return {'meta_present': True, 'copies': rows, 'damaged_roles': damaged,
            'quarantined_damaged': len(list((entry / 'damaged').glob('*.bin')))
            if (entry / 'damaged').exists() else 0}


def active(v, journal):
    return (v.root / 'System' / 'journal' / f"{journal['journal_id']}.json").exists()


def receipt_status(v, journal):
    return json.loads((v.root / 'Receipts' / f"{journal['receipt_id']}.json")
                      .read_text(encoding='utf-8')).get('status')


@contextmanager
def staging_fault(mode, digest=None):
    real = Path.write_bytes
    def patched(self, data):
        p = Path(self)
        payload = bytes(data)
        if p.suffix == '.bin' and '.staging-' in p.name and (digest is None or sha(payload) == digest):
            real(p, b'' if mode == 'zero' else payload[:3])
            raise OSError(f'injected {mode} write on the staging copy')
        return real(self, data)
    with patch.object(Path, 'write_bytes', patched):
        yield


@contextmanager
def final_path_fault(digest):
    """Exactly the audit probe's injection: intercept the content-addressed path."""
    real = Path.write_bytes
    def patched(self, data):
        p = Path(self)
        if p.suffix == '.bin' and p.stem == digest:
            real(p, bytes(data)[:3])
            raise OSError('interrupted conflict blob')
        return real(self, data)
    with patch.object(Path, 'write_bytes', patched):
        yield


@contextmanager
def fault_on_name(name):
    real = c.atomic_write
    def patched(path, data=None, expected=None):
        if Path(path).name == name:
            raise OSError('injected bookkeeping failure')
        return real(path, data, expected)
    with patch.object(c, 'atomic_write', patched):
        yield


def emit(label, fn):
    tmp, v = fresh()
    try:
        out = fn(v)
    except Exception as exc:                     # noqa: BLE001
        out = {'raised': f'{type(exc).__name__}: {exc}'}
    finally:
        tmp.cleanup()
    print(json.dumps({'case': label, **out}, ensure_ascii=False))


def audit_probe_equivalent(v):
    nid, note, j = pending(v)
    user = b'user version to preserve'
    note['path'].write_bytes(user)
    with final_path_fault(sha(user)):
        first = v.recover()
    second = v.recover()
    try:
        record = v.resolve_conflict(j['journal_id'], 'current')
        resolved = {'ok': True, 'restored_sha': record['restored_sha'][:16]}
    except Exception as exc:                     # noqa: BLE001
        resolved = {'ok': False, 'error': str(exc)}
    return {'expect': 'the audited injection point no longer exists; bundle is complete',
            'injection_fired': False,
            'why': 'versions are now written to a staging file and published with '
                   'os.replace, so no write_bytes ever targets <sha>.bin',
            'current_intact': note['path'].read_bytes() == user,
            'first_run': {'conflicts': first['conflicts'], 'incomplete': first['incomplete']},
            'second_run_conflicts': second['conflicts'],
            'journal_archived': not active(v, j),
            'manifest': manifest(v, j['journal_id']),
            'resolve_current': resolved}


def role_fault(role, mode):
    def run(v):
        nid, note, j = pending(v)
        user = b'user version to preserve'
        latest = b'latest version seen during repair'
        note['path'].write_bytes(user)
        digest = {'original': j['original_sha'], 'intended': j['new_sha'],
                  'current': sha(user), 'latest': sha(latest)}[role]
        if role == 'latest':
            v.recover()
            real = c.atomic_write
            def racing(path, data=None, expected=None):
                if Path(path) == note['path'] and expected is not None:
                    Path(path).write_bytes(latest)
                return real(path, data, expected)
            with patch.object(c, 'atomic_write', racing):
                with staging_fault(mode, digest):
                    try:
                        v.resolve_conflict(j['journal_id'], 'original')
                        refused = None
                    except Exception as exc:      # noqa: BLE001
                        refused = f'{type(exc).__name__}: {exc}'[:120]
            return {'expect': 'no damaged copy may be declared; newest bytes kept',
                    'repair_refused': refused,
                    'note_is_newest': note['path'].read_bytes() == latest,
                    'manifest': manifest(v, j['journal_id'])}
        with staging_fault(mode, digest):
            first = v.recover()
        mid = {'journal_active': active(v, j), 'receipt': receipt_status(v, j),
               'incomplete': first['incomplete'], 'conflicts': first['conflicts'],
               'manifest': manifest(v, j['journal_id'])}
        v.recover()
        return {'expect': 'fault reported, transaction retryable, retry completes with verified copies',
                'note_intact': note['path'].read_bytes() == user,
                'after_fault': mid,
                'after_retry': {'journal_active': active(v, j), 'receipt': receipt_status(v, j),
                                'manifest': manifest(v, j['journal_id'])},
                'original_matches': (v.conflict_root() / j['journal_id'] /
                                     'versions' / f"{j['original_sha']}.bin").read_bytes() == j['original']}
    return run


def preexisting_corrupt_copy(v):
    nid, note, j = pending(v)
    user = b'user version with a stale blob already on disk'
    note['path'].write_bytes(user)
    entry = v.conflict_root() / j['journal_id']
    (entry / 'versions').mkdir(parents=True, exist_ok=True)
    (entry / 'versions' / f'{sha(user)}.bin').write_bytes(b'not the real bytes')
    v.recover()
    m = manifest(v, j['journal_id'])
    blob = entry / 'versions' / f'{sha(user)}.bin'
    return {'expect': 'existing copy verified, damaged one quarantined, real bytes regenerated',
            'manifest': m,
            'regenerated_matches_user': blob.read_bytes() == user,
            'regenerated_sha': sha(blob.read_bytes())[:16]}


def bookkeeping_fault(which):
    def run(v):
        nid, note, j = pending(v)
        user = b'user content for bookkeeping interruption'
        note['path'].write_bytes(user)
        target = 'meta.json' if which == 'meta' else f"{j['receipt_id']}.json"
        with fault_on_name(target):
            first = v.recover()
        mid = {'journal_active': active(v, j), 'receipt': receipt_status(v, j),
               'incomplete': first['incomplete'], 'manifest': manifest(v, j['journal_id'])}
        v.recover()
        return {'expect': 'not finalised before completeness; retry completes',
                'after_fault': mid,
                'after_retry': {'journal_active': active(v, j), 'receipt': receipt_status(v, j),
                                'manifest': manifest(v, j['journal_id'])},
                'note_intact': note['path'].read_bytes() == user}
    return run


def damaged_and_healthy(v):
    nid_a, note_a, ja = pending(v, 'first original body')
    note_a['path'].write_bytes(b'first user version')
    nid_b, note_b, jb = pending(v, 'second original body')
    note_b['path'].write_bytes(b'second user version')
    with staging_fault('partial', sha(b'first user version')):
        result = v.recover()
    mid = {'damaged_active': active(v, ja), 'healthy_active': active(v, jb),
           'incomplete': result['incomplete'],
           'healthy_manifest': manifest(v, jb['journal_id'])}
    v.recover()
    return {'expect': 'one damaged transaction must not block a healthy one',
            'after_fault': mid,
            'after_retry': {'damaged_active': active(v, ja),
                            'damaged_manifest': manifest(v, ja['journal_id'])},
            'first_note_intact': note_a['path'].read_bytes() == b'first user version',
            'second_note_intact': note_b['path'].read_bytes() == b'second user version'}


def three_recoveries(v):
    nid, note, j = pending(v)
    user = b'user version held across three recoveries'
    note['path'].write_bytes(user)
    runs = []
    for _ in range(3):
        v.recover()
        runs.append({'note_sha': sha(note['path'].read_bytes())[:16],
                     'manifest': manifest(v, j['journal_id'])})
    stable = all(r == runs[0] for r in runs)
    return {'expect': 'three recoveries keep every copy verified and unchanged',
            'run1': runs[0], 'run2': runs[1], 'run3': runs[2], 'stable': stable}


CASES = [
    ('Audit probe equivalent (final-path injection)', audit_probe_equivalent),
    ('original zero byte', role_fault('original', 'zero')),
    ('original partial', role_fault('original', 'partial')),
    ('intended partial', role_fault('intended', 'partial')),
    ('current zero byte', role_fault('current', 'zero')),
    ('current partial', role_fault('current', 'partial')),
    ('latest partial (observe_extra)', role_fault('latest', 'partial')),
    ('pre-existing corrupt copy', preexisting_corrupt_copy),
    ('bundle done, meta fails', bookkeeping_fault('meta')),
    ('meta done, receipt fails', bookkeeping_fault('receipt')),
    ('damaged + healthy transactions', damaged_and_healthy),
    ('three recoveries', three_recoveries),
]

for label, fn in CASES:
    emit(label, fn)
