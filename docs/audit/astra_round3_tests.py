import sys,tempfile,shutil,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from services import vault_core as c
def run(label,fn):
 with tempfile.TemporaryDirectory(dir=ROOT/'docs/audit') as t:
  p=Path(t)/'Knowledge-OS-Lab';shutil.copytree(ROOT/'vault-lab-template',p);v=c.Vault(p)
  n=v.capture('现金流 original','synthetic');pr=v.propose(n);note=v.find(n)
  try: print(label,json.dumps(fn(v,p,n,pr,note),ensure_ascii=False))
  except Exception as e: print(label,type(e).__name__,str(e))
def leave(v,n,pr,note):
 real=c.atomic_write
 def fail(path,data,expected=None):
  if path==note['path']:raise OSError('interrupted before note write')
  return real(path,data,expected)
 with patch.object(c,'atomic_write',fail):
  try:v.approve(n,proposal_id=pr['proposal_id'])
  except OSError:pass
def foreign(v,p,n,pr,note):
 leave(v,n,pr,note);edited=note['bytes']+b'\nNEW USER EDIT';note['path'].write_bytes(edited)
 r=v.recover()
 return {'edit_preserved':note['path'].read_bytes()==edited,'recover':r}
def stale(v,p,n,pr,note):
 leave(v,n,pr,note)
 target=next(iter(pr['candidate_revisions']));v.find(target)['path'].unlink()
 tax=p/'System/taxonomy.json';o=json.loads(tax.read_text(encoding='utf-8'));o['domains'][0]['label']='changed';tax.write_text(json.dumps(o),encoding='utf-8')
 r=v.recover();return {'status':v.find(n)['meta']['ai_status'],'links':v.find(n)['meta'].get('related'),'recover':r}
def archive(v,p,n,pr,note):
 leave(v,n,pr,note);note['path'].write_bytes(b'broken');v.recover();r=v.recover()
 return {'second_recover':r,'status':v.find(n)['meta']['ai_status']}
def relink(v,p,n,pr,note):
 v.approve(n,proposal_id=pr['proposal_id']);a=v.find(n);a['meta']['domains']=['D01'];a['path'].write_bytes(c.write_document(a,a['meta']))
 target=next(iter(pr['candidate_revisions']));v.find(target)['path'].rename(p/'Notes/Renamed.md')
 v.relink();v.revoke(n,'undo')
 return {'domains_after_revoke':v.find(n)['meta']['domains']}
for label,fn in [('C01 overwrite legitimate edit',foreign),('C02 stale journal publishes',stale),('C03 archive replay',archive),('C04 relink launders edit',relink)]:run(label,fn)
