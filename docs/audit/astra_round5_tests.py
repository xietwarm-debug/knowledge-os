import sys,tempfile,shutil,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from services import vault_core as c
with tempfile.TemporaryDirectory(dir=ROOT/'docs/audit') as t:
 p=Path(t)/'Knowledge-OS-Lab';shutil.copytree(ROOT/'vault-lab-template',p);v=c.Vault(p)
 n=v.capture('original synthetic','synthetic');pr=v.propose(n);note=v.find(n);real=c.atomic_write
 def stop(path,data,expected=None):
  if path==note['path']:raise OSError('before note')
  return real(path,data,expected)
 with patch.object(c,'atomic_write',stop):
  try:v.approve(n,proposal_id=pr['proposal_id'])
  except OSError:pass
 jp=v.active_journal_files()[0];j=c.Journal.load(jp);user=b'user version to preserve';note['path'].write_bytes(user)
 realbytes=Path.write_bytes
 def half(self,data):
  if self.suffix=='.bin' and self.stem==c.sha(user):
   realbytes(self,data[:3]);raise OSError('interrupted conflict blob')
  return realbytes(self,data)
 with patch.object(Path,'write_bytes',half):v.recover()
 result=v.recover();entry=v.conflict_root()/j['journal_id']
 meta=json.loads((entry/'meta.json').read_text(encoding='utf-8'))
 broken=[o['role'] for o in meta['observations'] if c.sha((entry/o['file']).read_bytes())!=o['sha']]
 print(json.dumps({'current_intact':note['path'].read_bytes()==user,'declared_complete_but_bad_roles':broken,'journal_archived':not jp.exists(),'result':result}))
 try:v.resolve_conflict(j['journal_id'],'current')
 except c.VaultError as e:print('resolve current:',str(e))
