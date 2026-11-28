"""End-to-end demo on the delivered lab, recorded for the audit handoff."""
import json, sys
from pathlib import Path
sys.path.insert(0, '.')
from services.vault_core import Vault, read_note_bytes

v = Vault(Path('Knowledge-OS-Lab'))
target = next(n['meta']['id'] for n in (read_note_bytes(v.read_bytes(p), p) for p in Path('Knowledge-OS-Lab/Inbox').glob('*.md'))
              if '盈利' in n['body'].decode('utf-8'))
log = {}
p = v.propose(target)
log['propose'] = {'proposal_id': p['proposal_id'], 'content_hash': p['content_hash'][:16], 'domains': p['response']['domain_ids']}
log['approve'] = v.approve(target, proposal_id=p['proposal_id'])
log['status_after_approve'] = v.find(target)['meta']['ai_status']
log['recover_1'] = v.recover()
log['revoke'] = v.revoke(target, '演示撤销')
log['status_after_revoke'] = v.find(target)['meta']['ai_status']
log['recover_2'] = v.recover()
receipts = {}
for q in Path('Knowledge-OS-Lab/Receipts').glob('*.json'):
    r = json.loads(q.read_text(encoding='utf-8'))
    receipts[r['action']] = r['status']
log['receipts'] = receipts
print(json.dumps(log, ensure_ascii=False, indent=2))
