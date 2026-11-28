"""End-to-end demo on the delivered lab: approve, rename, relink, revoke.

Shows R4 (links follow real vault paths) and R2 (revoke is an append-only event).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, '.')
from services.vault_core import Vault, read_note_bytes

v = Vault(Path('Knowledge-OS-Lab'))
target_note = next(n['meta']['id']
                   for n in (read_note_bytes(v.read_bytes(p), p) for p in Path('Knowledge-OS-Lab/Inbox').glob('*.md'))
                   if '盈利' in n['body'].decode('utf-8'))
log = {}

p = v.propose(target_note)
log['propose'] = {'proposal_id': p['proposal_id'], 'domains': p['response']['domain_ids'],
                  'candidates': list(p['candidate_revisions'])}
log['approve'] = v.approve(target_note, proposal_id=p['proposal_id'])
log['links_after_approve'] = v.find(target_note)['meta']['related']
log['resolved'] = [v.resolve_link(l).relative_to(v.root).as_posix() for l in v.find(target_note)['meta']['related']]

# Rename the linked target, then repair links from the receipt's target ids.
cid = list(p['candidate_revisions'])[0]
old = v.find(cid)['path']
new = old.with_name('现金流 概念卡.md')
old.rename(new)
log['renamed_to'] = new.name
log['relink'] = v.relink()
log['links_after_relink'] = v.find(target_note)['meta']['related']
log['resolved_after_relink'] = [v.resolve_link(l).relative_to(v.root).as_posix()
                                for l in v.find(target_note)['meta']['related']]

log['revoke'] = v.revoke(target_note, '演示撤销：追加事件，不改写历史')
log['status_after_revoke'] = v.find(target_note)['meta']['ai_status']
log['links_after_revoke'] = v.find(target_note)['meta']['related']
log['recover'] = v.recover()
receipts = {}
for q in Path('Knowledge-OS-Lab/Receipts').glob('*.json'):
    r = json.loads(q.read_text(encoding='utf-8'))
    receipts[r['action']] = r['status']
log['receipts'] = receipts
print(json.dumps(log, ensure_ascii=False, indent=2))
