"""End-to-end demo on a TEMPORARY copy of the delivered lab.

Shows R4 (links follow real vault paths), C04 (relink keeps the approval
baseline), and R2 (revoke is an append-only event). The delivered vault is
never modified by this script.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, '.')
from services.vault_core import Vault, read_note_bytes

src = Path('Knowledge-OS-Lab')
log = {}
with tempfile.TemporaryDirectory(dir='sandbox') as tmp:
    root = Path(tmp) / 'Knowledge-OS-Lab'
    shutil.copytree(src, root)
    v = Vault(root)

    target_note = next(
        n['meta']['id']
        for n in (read_note_bytes(v.read_bytes(p), p) for p in root.joinpath('Inbox').glob('*.md'))
        if not n['meta'].get('review_ref') and '盈利' in n['body'].decode('utf-8'))

    p = v.propose(target_note)
    log['propose'] = {'proposal_id': p['proposal_id'], 'domains': p['response']['domain_ids'],
                      'candidates': list(p['candidate_revisions'])}
    rid = v.approve(target_note, proposal_id=p['proposal_id'])
    log['approve'] = rid
    log['links_after_approve'] = v.find(target_note)['meta']['related']
    log['resolved'] = [v.resolve_link(l).relative_to(v.root).as_posix()
                       for l in v.find(target_note)['meta']['related']]

    # Rename the linked target, then repair links from the receipt's target ids.
    cid = list(p['candidate_revisions'])[0]
    old = v.find(cid)['path']
    new = old.with_name('现金流 概念卡.md')
    old.rename(new)
    log['renamed_to'] = new.name
    receipt_before = json.loads((root / 'Receipts' / f'{rid}.json').read_text(encoding='utf-8'))
    log['relink'] = v.relink()
    receipt_after = json.loads((root / 'Receipts' / f'{rid}.json').read_text(encoding='utf-8'))
    log['links_after_relink'] = v.find(target_note)['meta']['related']
    log['resolved_after_relink'] = [v.resolve_link(l).relative_to(v.root).as_posix()
                                    for l in v.find(target_note)['meta']['related']]
    log['approval_baseline_unchanged'] = (
        receipt_before.get('applied_revision') == receipt_after.get('applied_revision'))
    log['relink_history_entries'] = len(receipt_after.get('relink_history') or [])

    log['revoke'] = v.revoke(target_note, '演示撤销：追加事件，不改写历史')
    after = v.find(target_note)
    log['status_after_revoke'] = after['meta']['ai_status']
    log['links_after_revoke'] = after['meta']['related']
    log['recover'] = v.recover()
    log['receipts'] = {json.loads(q.read_text(encoding='utf-8'))['action']:
                       json.loads(q.read_text(encoding='utf-8'))['status']
                       for q in (root / 'Receipts').glob('*.json')}
print(json.dumps(log, ensure_ascii=False, indent=2))
