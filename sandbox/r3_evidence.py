"""Round-3 evidence: expected vs actual state per injection point, with SHAs.

Read-only with respect to the project: every case runs on a temporary synthetic
copy that is deleted afterwards.
"""
import json
import shutil
import sys
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services import vault_core as c
from services.vault_core import Vault, Journal, sha, write_document


def fresh():
    tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
    root = Path(tmp.name) / 'Knowledge-OS-Lab'
    shutil.copytree(ROOT / 'vault-lab-template', root)
    return tmp, Vault(root)


def state(v, nid):
    p = v.root / 'Inbox' / f'{nid}.md'
    raw = p.read_bytes() if p.exists() else None
    meta = None
    if raw is not None:
        try:
            from services.vault_core import read_note_bytes
            meta = read_note_bytes(raw, p)['meta']
        except Exception:
            meta = None
    jd = v.root / 'System' / 'journal'
    ad = jd / 'archive'
    cd = v.root / 'System' / 'conflicts'
    receipts = {}
    for q in (v.root / 'Receipts').glob('*.json'):
        r = json.loads(q.read_text(encoding='utf-8'))
        receipts[r['action']] = r['status']
    return {'note_sha': (sha(raw)[:16] if raw is not None else None),
            'note_bytes': (len(raw) if raw is not None else None),
            'parsed': meta is not None,
            'ai_status': meta['ai_status'] if meta else None,
            'review_ref': (meta.get('review_ref')[:8] if meta and meta.get('review_ref') else None),
            'related': meta.get('related') if meta else None,
            'domains': meta.get('domains') if meta else None,
            'receipts': receipts,
            'active_journals': len(list(jd.glob('*.json'))) if jd.exists() else 0,
            'archived_journals': len(list(ad.rglob('*.json'))) if ad.exists() else 0,
            'conflict_bundles': len(list(cd.iterdir())) if cd.exists() else 0}


def interrupt_before_note(v, nid, pr):
    note = v.find(nid)
    real = c.atomic_write
    def fail(path, data, expected=None):
        if Path(path) == note['path']:
            raise OSError('interrupted before note write')
        return real(path, data, expected)
    with patch.object(c, 'atomic_write', fail):
        try:
            v.approve(nid, proposal_id=pr['proposal_id'])
        except OSError:
            pass
    return note


def case(label, fn):
    tmp, v = fresh()
    try:
        out = fn(v)
    except Exception as exc:                      # noqa: BLE001 - evidence only
        out = {'raised': f'{type(exc).__name__}: {exc}'}
    finally:
        tmp.cleanup()
    print(json.dumps({'case': label, **out}, ensure_ascii=False))


def c01_append(v):
    nid = v.capture('现金流 original', 'synthetic')
    pr = v.propose(nid)
    note = interrupt_before_note(v, nid, pr)
    before = note['bytes'] + b'\nNEW USER EDIT'
    note['path'].write_bytes(before)
    rec = v.recover()
    after = state(v, nid)
    return {'expect': 'current bytes preserved, conflicts=1, not approved',
            'before_sha': sha(before)[:16], 'after_sha': after['note_sha'],
            'byte_identical': sha(note['path'].read_bytes()) == sha(before),
            'conflicts': rec['conflicts'], 'state': after}


def bundle_versions(v):
    """Every byte blob preserved in any conflict bundle, keyed by SHA."""
    out = {}
    root = v.root / 'System' / 'conflicts'
    for p in root.rglob('*.bin') if root.exists() else []:
        out[sha(p.read_bytes())] = p.read_bytes()
    return out


def c01_truncate(v):
    nid = v.capture('现金流 original', 'synthetic')
    pr = v.propose(nid)
    note = interrupt_before_note(v, nid, pr)
    original_sha = sha(note['bytes'])
    note['path'].write_bytes(b'')
    rec = v.recover()
    versions = bundle_versions(v)
    return {'expect': 'D01: emptied file stays empty; original preserved in the bundle',
            'note_after_sha': sha(note['path'].read_bytes())[:16],
            'note_left_empty': note['path'].read_bytes() == b'',
            'conflicts': rec['conflicts'],
            'original_sha': original_sha[:16],
            'original_preserved_byte_exact': versions.get(original_sha) == note['bytes']}


def c01_halfwrite(v):
    nid = v.capture('现金流 original', 'synthetic')
    pr = v.propose(nid)
    note = interrupt_before_note(v, nid, pr)
    original_sha = sha(note['bytes'])
    jp = next((v.root / 'System' / 'journal').glob('*.json'))
    new = Journal.load(jp)['new']
    note['path'].write_bytes(new[:12])
    rec = v.recover()
    versions = bundle_versions(v)
    return {'expect': 'D01: a byte prefix is not proof of a half write; nothing overwritten',
            'note_after_sha': sha(note['path'].read_bytes())[:16],
            'half_write_left_in_place': note['path'].read_bytes() == new[:12],
            'conflicts': rec['conflicts'],
            'original_preserved_byte_exact': versions.get(original_sha) == note['bytes'],
            'intended_preserved_byte_exact': versions.get(sha(new)) == new}


def c01_recreate(v):
    nid = v.capture('现金流 original', 'synthetic')
    pr = v.propose(nid)
    note = interrupt_before_note(v, nid, pr)
    note['path'].unlink()
    recreated = note['bytes'].replace(b'original', b'recreated-by-user')
    note['path'].write_bytes(recreated)
    rec = v.recover()
    return {'expect': 'deleted+recreated file preserved, conflicts=1',
            'byte_identical': sha(note['path'].read_bytes()) == sha(recreated),
            'conflicts': rec['conflicts']}


def c02_stale(v):
    nid = v.capture('现金流 original', 'synthetic')
    pr = v.propose(nid)
    note = interrupt_before_note(v, nid, pr)
    before_sha = sha(note['bytes'])
    target = next(iter(pr['candidate_revisions']))
    v.find(target)['path'].unlink()
    tax = v.root / 'System' / 'taxonomy.json'
    obj = json.loads(tax.read_text(encoding='utf-8'))
    obj['domains'][0]['label'] = 'changed'
    tax.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
    rec = v.recover()
    return {'expect': 'not published: pending, no links, receipt stale',
            'note_unchanged': sha(note['path'].read_bytes()) == before_sha,
            'recover': {k: rec[k] for k in ('journals_reapplied', 'skipped_terminal', 'conflicts')},
            'state': state(v, nid)}


def c02_missing_receipt(v):
    nid = v.capture('现金流 original', 'synthetic')
    pr = v.propose(nid)
    interrupt_before_note(v, nid, pr)
    for p in (v.root / 'Receipts').glob('*.json'):
        p.unlink()
    rec = v.recover()
    return {'expect': 'no success claim: not approved, quarantined/conflict >= 1',
            'journals_completed': rec['journals_completed'],
            'journals_reapplied': rec['journals_reapplied'],
            'quarantined': len(rec['quarantined']), 'conflicts': rec['conflicts'],
            'ai_status': state(v, nid)['ai_status']}


def c03_idempotent(v):
    nid = v.capture('现金流 original', 'synthetic')
    pr = v.propose(nid)
    note = interrupt_before_note(v, nid, pr)
    note['path'].write_bytes(b'broken')
    snaps = []
    for _ in range(3):
        rec = v.recover()
        snaps.append({'sha': sha(note['path'].read_bytes())[:16], 'state': state(v, nid),
                      'reapplied': rec['journals_reapplied'], 'completed': rec['journals_completed'],
                      'conflicts': rec['conflicts']})
    return {'expect': 'recover #2 and #3 identical to #1 for note/receipts/journals/archive',
            'run1': snaps[0], 'run2': snaps[1], 'run3': snaps[2],
            # Business state must be stable; the per-run work counters legitimately
            # differ because the first run is the one that does the work.
            'business_state_stable_2': snaps[1]['state'] == snaps[0]['state'],
            'business_state_stable_3': snaps[2]['state'] == snaps[1]['state']}


def c04_manual_edit(v):
    nid = v.capture('现金流 original', 'synthetic')
    pr = v.propose(nid)
    v.approve(nid, proposal_id=pr['proposal_id'])
    cur = v.find(nid)
    meta = dict(cur['meta']); meta['domains'] = ['D01']
    cur['path'].write_bytes(write_document(cur, meta))
    target = next(iter(pr['candidate_revisions']))
    tp = v.find(target)['path']
    tp.rename(tp.parent / 'Renamed Evidence.md')
    relink = v.relink()
    domains_after_relink = v.find(nid)['meta']['domains']
    try:
        v.revoke(nid, 'undo')
        revoked, raised = True, None
    except Exception as exc:                      # noqa: BLE001
        revoked, raised = False, f'{type(exc).__name__}: {exc}'
    return {'expect': 'D01 preserved; revoke refused explicitly or D01 kept',
            'relink': relink, 'domains_after_relink': domains_after_relink,
            'revoke_succeeded': revoked, 'revoke_error': raised,
            'domains_after_revoke': v.find(nid)['meta']['domains']}


def c04_baseline(v):
    nid = v.capture('现金流 original', 'synthetic')
    pr = v.propose(nid)
    rid = v.approve(nid, proposal_id=pr['proposal_id'])
    rp = v.root / 'Receipts' / f'{rid}.json'
    before = json.loads(rp.read_text(encoding='utf-8')).get('applied_revision')
    target = next(iter(pr['candidate_revisions']))
    tp = v.find(target)['path']
    tp.rename(tp.parent / 'Moved Evidence.md')
    v.relink()
    after = json.loads(rp.read_text(encoding='utf-8'))
    return {'expect': 'applied_revision unchanged; relink_history recorded',
            'applied_revision_before': before[:16],
            'applied_revision_after': after['applied_revision'][:16],
            'unchanged': before == after['applied_revision'],
            'relink_history': len(after.get('relink_history') or [])}


def hardening_traversal(v):
    nid = v.capture('现金流 original', 'synthetic')
    pr = v.propose(nid)
    interrupt_before_note(v, nid, pr)
    escape = f'escaped-{uuid.uuid4().hex[:8]}.md'
    jp = next((v.root / 'System' / 'journal').glob('*.json'))
    obj = json.loads(jp.read_text(encoding='utf-8'))
    obj['note_relpath'] = '../../' + escape
    jp.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
    rec = v.recover()
    return {'expect': 'quarantined, nothing written outside the vault',
            'quarantined': len(rec['quarantined']),
            'conflicts': rec['conflicts'],
            'escaped_file_exists': (ROOT / escape).exists() or (Path(v.root).parent / escape).exists()}


def hardening_tampered(v):
    nid = v.capture('现金流 original', 'synthetic')
    pr = v.propose(nid)
    interrupt_before_note(v, nid, pr)
    jp = next((v.root / 'System' / 'journal').glob('*.json'))
    obj = json.loads(jp.read_text(encoding='utf-8'))
    obj['new_b64'] = c.base64.b64encode(b'tampered').decode('ascii')
    jp.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
    rec = v.recover()
    return {'expect': 'quarantined; receipt not published via the receipt loop',
            'quarantined': len(rec['quarantined']), 'conflicts': rec['conflicts'],
            'ai_status': state(v, nid)['ai_status']}


CASES = [
    ('C01 user append', c01_append),
    ('C01 truncate to zero', c01_truncate),
    ('C01 half write prefix', c01_halfwrite),
    ('C01 delete then recreate', c01_recreate),
    ('C02 stale candidate+vocab', c02_stale),
    ('C02 receipt missing', c02_missing_receipt),
    ('C03 three recoveries', c03_idempotent),
    ('C04 manual domains edit', c04_manual_edit),
    ('C04 approval baseline', c04_baseline),
    ('Hardening path traversal', hardening_traversal),
    ('Hardening tampered journal', hardening_tampered),
]

for label, fn in CASES:
    case(label, fn)
