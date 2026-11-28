import sys,tempfile,shutil,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from services import vault_core as c
def run(mode):
 with tempfile.TemporaryDirectory(dir=ROOT/'docs/audit') as t:
  p=Path(t)/'Knowledge-OS-Lab';shutil.copytree(ROOT/'vault-lab-template',p);v=c.Vault(p)
  n=v.capture('cash original body','synthetic');pr=v.propose(n);note=v.find(n);real=c.atomic_write
  def stop(path,data,expected=None):
   if path==note['path']:raise OSError('before write')
   return real(path,data,expected)
  with patch.object(c,'atomic_write',stop):
   try:v.approve(n,proposal_id=pr['proposal_id'])
   except OSError:pass
  jp=v.active_journal_files()[0];j=c.Journal.load(jp)
  if mode=='prefix':
   edited=j['new'][:-4];note['path'].write_bytes(edited)
   result=v.recover()
  else:
   note['path'].write_bytes(j['new'][:8])
   edited=note['bytes']+b'\nEDITOR SAVED AFTER RECOVERY READ'
   def racing(path,data,expected=None):
    if path==note['path']:path.write_bytes(edited)
    return real(path,data,expected)
   with patch.object(c,'atomic_write',racing):result=v.recover()
  print(mode,json.dumps({'edit_preserved':note['path'].read_bytes()==edited,'conflict_snapshots':len(list((p/'System/conflicts').rglob('current.bin'))) if (p/'System/conflicts').exists() else 0,'result':result}))
for mode in ('prefix','recovery_race'):run(mode)

