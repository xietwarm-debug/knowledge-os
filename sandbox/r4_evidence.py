"""Round-4 evidence: D01, D02, conflict-bundle rerun, three-recovery idempotence.

Prints, for each case, the bytes actually on disk and every version preserved in
the conflict bundle with its SHA-256, so "all versions are retrievable" is
checkable rather than asserted. Runs only on temporary synthetic copies.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services import vault_core as c
from services.vault_core import Vault, sha, read_note_bytes


def fresh():
    tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
    root = Path(tmp.name) / 'Knowledge-OS-Lab'
    shutil.copytree(ROOT / 'vault-lab-template', root)
    return tmp, Vault(root)


def pending_journal(v, text='cash original body'):
    nid = v.capture(text, 'synthetic')
    pr = v.propose(nid)
    note = v.find(nid)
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
    return nid, note, Journal_load(v)


def Journal_load(v):
    return c.Journal.load(v.active_journal_files()[0])


def versions(v, journal_id):
    root = v.root / 'System' / 'conflicts' / journal_id
    out = []
    for p in sorted(root.rglob('*.bin')):
        data = p.read_bytes()
        out.append({'file': p.relative_to(root).as_posix(), 'sha': sha(data)[:16], 'bytes': len(data)})
    return out


def bundle_meta(v, journal_id):
    p = v.root / 'System' / 'conflicts' / journal_id / 'meta.json'
    if not p.exists():
        return None
    m = json.loads(p.read_text(encoding='utf-8'))
    return {'current_sha': (m.get('current_sha') or '')[:16],
            'observations': [{'role': o['role'], 'sha': o['sha'][:16], 'bytes': o['bytes']}
                             for o in m.get('observations') or []],
            'resolutions': m.get('resolutions') or []}


def run(label, fn):
    tmp, v = fresh()
    try:
        out = fn(v)
    except Exception as exc:                      # noqa: BLE001
        out = {'raised': f'{type(exc).__name__}: {exc}'}
    finally:
        tmp.cleanup()
    print(json.dumps({'case': label, **out}, ensure_ascii=False))


def d01_prefix(v):
    nid, note, j = pending_journal(v)
    edited = j['new'][:-4]                       # probe: looks exactly like a half write
    note['path'].write_bytes(edited)
    rec = v.recover()
    return {'expect': 'edit kept, conflicts=1, all three versions retrievable',
            'on_disk_sha': sha(note['path'].read_bytes())[:16],
            'edit_preserved': note['path'].read_bytes() == edited,
            'conflicts': rec['conflicts'], 'recovered_from_journal': rec['recovered_from_journal'],
            'original_sha': j['original_sha'][:16], 'intended_sha': j['new_sha'][:16],
            'versions': versions(v, j['journal_id']), 'meta': bundle_meta(v, j['journal_id'])}


def d01_empty(v):
    nid, note, j = pending_journal(v)
    note['path'].write_bytes(b'')
    rec = v.recover()
    return {'expect': 'empty file stays empty; original and intended preserved',
            'still_empty': note['path'].read_bytes() == b'',
            'conflicts': rec['conflicts'], 'versions': versions(v, j['journal_id'])}


def d02_race(v):
    """Mirror of the audit probe: hook our write on the note path."""
    nid, note, j = pending_journal(v)
    note['path'].write_bytes(j['new'][:8])
    edited = note['bytes'] + b'\nEDITOR SAVED AFTER RECOVERY READ'
    real = c.atomic_write
    fired = {'note_write_attempted': False}
    def racing(path, data=None, expected=None):
        if Path(path) == note['path']:
            fired['note_write_attempted'] = True
            Path(path).write_bytes(edited)
        return real(path, data, expected)
    with patch.object(c, 'atomic_write', racing):
        rec = v.recover()
    return {'expect': 'recovery performs no note write on the conflict path',
            'note_write_attempted': fired['note_write_attempted'],
            'on_disk_is_what_the_probe_left': note['path'].read_bytes() == j['new'][:8],
            'conflicts': rec['conflicts'], 'versions': versions(v, j['journal_id']),
            'note': ('the audit probe reports edit_preserved=false because its simulated editor '
                     'save is triggered by our note write, which no longer happens; '
                     'test_D02_* cover the case where the editor really saves')}


def d02_editor_then_repair(v):
    nid, note, j = pending_journal(v)
    note['path'].write_bytes(b'user version A')
    v.recover()
    newer = b'user version B saved during repair'
    real = c.atomic_write
    def racing(path, data=None, expected=None):
        if Path(path) == note['path'] and expected is not None:
            Path(path).write_bytes(newer)
        return real(path, data, expected)
    with patch.object(c, 'atomic_write', racing):
        try:
            v.resolve_conflict(j['journal_id'], 'original')
            raised = None
        except Exception as exc:                  # noqa: BLE001
            raised = f'{type(exc).__name__}: {exc}'
    return {'expect': 'repair aborts, newest edit kept and preserved',
            'repair_refused': raised, 'newest_edit_kept': note['path'].read_bytes() == newer,
            'versions': versions(v, j['journal_id'])}


def d03_rerun(v):
    nid, note, j = pending_journal(v)
    note['path'].write_bytes(b'user version one')
    v.recover()
    after_first = versions(v, j['journal_id'])
    archived = list((v.root / 'System' / 'journal' / 'archive').glob('*.json'))[0]
    (v.root / 'System' / 'journal' / archived.name).write_bytes(archived.read_bytes())
    second = b'user version two after interruption'
    note['path'].write_bytes(second)
    rec = v.recover()
    after_second = versions(v, j['journal_id'])
    return {'expect': 'never overwrite a preserved version; both user versions survive',
            'versions_after_first': after_first, 'versions_after_second': after_second,
            'first_still_present': sha(b'user version one')[:16] in [x['sha'] for x in after_second],
            'second_present': sha(second)[:16] in [x['sha'] for x in after_second],
            'original_present': j['original_sha'][:16] in [x['sha'] for x in after_second],
            'intended_present': j['new_sha'][:16] in [x['sha'] for x in after_second],
            'on_disk_is_second': note['path'].read_bytes() == second,
            'conflicts': rec['conflicts'], 'meta': bundle_meta(v, j['journal_id'])}


def three_recoveries(v):
    nid, note, j = pending_journal(v)
    note['path'].write_bytes(b'content held across three recoveries')
    snaps = []
    business = []
    for _ in range(3):
        rec = v.recover()
        snap = {'on_disk_sha': sha(note['path'].read_bytes())[:16],
                'versions': versions(v, j['journal_id']),
                'receipts': sorted(f"{r['action']}:{r['status']}" for r in
                                   (json.loads(p.read_text(encoding='utf-8'))
                                    for p in (v.root / 'Receipts').glob('*.json'))),
                'conflicts_this_run': rec['conflicts'], 'skipped_this_run': rec['skipped_terminal']}
        snaps.append(snap)
        business.append({k: snap[k] for k in ('on_disk_sha', 'versions', 'receipts')})
    return {'expect': 'business state identical across three recoveries',
            'run1': snaps[0], 'run2': snaps[1], 'run3': snaps[2],
            # The per-run work counters differ by design: the first run does the work.
            'business_stable_2': business[1] == business[0],
            'business_stable_3': business[2] == business[1]}


def explicit_repair(v):
    nid, note, j = pending_journal(v)
    note['path'].write_bytes(b'user version to replace deliberately')
    v.recover()
    record = v.resolve_conflict(j['journal_id'], 'original')
    return {'expect': 'explicit choice restores the original byte-exactly',
            'record': record, 'on_disk_sha': sha(note['path'].read_bytes())[:16],
            'original_sha': j['original_sha'][:16],
            'byte_identical': sha(note['path'].read_bytes()) == j['original_sha'],
            'body_ok': read_note_bytes(note['path'].read_bytes(), note['path'])['body'] == j['original'].split(b'---\n')[-1]}


def positive_controls(v):
    nid, note, j = pending_journal(v)
    a = v.recover()                              # note == original
    published = v.find(nid)['meta']['ai_status']
    nid2, note2, j2 = pending_journal(v, 'second body')
    note2['path'].write_bytes(j2['new'])         # note == intended
    b = v.recover()
    return {'expect': 'original -> gate publishes; intended -> bookkeeping only',
            'original_case': {'reapplied': a['journals_reapplied'], 'conflicts': a['conflicts'],
                              'ai_status': published},
            'intended_case': {'completed': b['journals_completed'], 'conflicts': b['conflicts']}}


CASES = [
    ('D01 prefix of intended', d01_prefix),
    ('D01 emptied file', d01_empty),
    ('D02 recovery race (probe mirror)', d02_race),
    ('D02 editor save during explicit repair', d02_editor_then_repair),
    ('D03 conflict bundle rerun', d03_rerun),
    ('Three recoveries', three_recoveries),
    ('Explicit repair', explicit_repair),
    ('Positive controls', positive_controls),
]

for label, fn in CASES:
    run(label, fn)
