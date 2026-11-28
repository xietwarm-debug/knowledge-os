import sys,shutil,tempfile,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from services import vault_core as c
from services.remote_gate import merge_remote
def run(name,fn):
 with tempfile.TemporaryDirectory(dir=ROOT/'docs/audit') as t:
  p=Path(t)/'Knowledge-OS-Lab';shutil.copytree(ROOT/'vault-lab-template',p);v=c.Vault(p)
  try:r=fn(v,p)
  except Exception as e:r=type(e).__name__+': '+str(e)
  print(name,json.dumps(r,ensure_ascii=False))
def native(v,p):
 n=v.capture('现金流','synthetic');(p/'Inbox/new.md').write_text('new text');v.propose(n)
def renamed(v,p):
 n=v.capture('现金流','synthetic');pr=v.propose(n);target=next(iter(pr['candidate_revisions']))
 v.find(target)['path'].rename(p/'Notes/Readable.md')
 v.approve(n,proposal_id=pr['proposal_id'])
 return {'links':v.find(n)['meta']['related'],'target_filename':v.find(target)['path'].name}
def revoke(v,p):
 n=v.capture('现金流','synthetic');pr=v.propose(n);v.approve(n,proposal_id=pr['proposal_id']);real=c.atomic_write;count=0
 def fail(path,*a,**k):
  nonlocal count
  count+=1
  if count==3:raise OSError('crash after note write')
  return real(path,*a,**k)
 with patch.object(c,'atomic_write',fail):
  try:v.revoke(n,'undo')
  except OSError:pass
 return v.recover()
def malformed(v,p):
 n=v.capture('现金流','synthetic');pr=v.propose(n)
 data={'type':[],'statement_kind':'question','domain_ids':[],'approved_topic_ids':[],'links':[],'verification':'unverified'}
 return merge_remote(pr,json.dumps(data),{},v.registry)
def vocab(v,p):
 n=v.capture('现金流','synthetic');pr=v.propose(n);v.registry['domains'][0]['label']='changed'
 return v.approve(n,proposal_id=pr['proposal_id'])
def crash(v,p):
 n=v.capture('现金流 body','synthetic');pr=v.propose(n)
 real=c.atomic_write
 def partial(path,data,expected=None):
  if path==v.find(n)['path']:
   path.write_bytes(data[:8]);raise OSError('partial in-place write')
  return real(path,data,expected)
 with patch.object(c,'atomic_write',partial):
  try:v.approve(n,proposal_id=pr['proposal_id'])
  except OSError:pass
 return v.recover()
for name,fn in [('B01 native blocks other note',native),('B02 renamed link',renamed),('B03 revoke after write crash',revoke),('B04 malformed enum',malformed),('B05 changed vocabulary',vocab),('B06 partial write recovery',crash)]:run(name,fn)
