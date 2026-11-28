"""Independent audit probes. All mutations stay in disposable synthetic copies."""
import sys,json,shutil,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from services import vault_core as c
from services.remote_gate import RemoteGate,merge_remote
results=[]
def run(name,fn):
    with tempfile.TemporaryDirectory(dir=ROOT/'docs/audit') as t:
        base=Path(t); p=base/'Knowledge-OS-Lab'
        shutil.copytree(ROOT/'vault-lab-template',p)
        v=c.Vault(p)
        try: result=fn(v,p,base)
        except Exception as e: result=type(e).__name__+': '+str(e)
        results.append({'case':name,'observation':result})
def cap(v):
    n=v.capture('为什么现金流不足？','synthetic'); return n,v.propose(n)
def rename(v,p,b):
    n=v.capture('hello','synthetic'); v.find(n)['path'].rename(p/'Inbox'/'Readable.md'); v.find(n)
def yaml(v,p,b):
    n=v.capture('hello','synthetic'); q=v.find(n)['path']; q.write_bytes(q.read_bytes().replace(b'type: "idea"',b'type: idea'));v.find(n)
def bom(v,p,b):
    n=v.capture('hello','synthetic'); q=v.find(n)['path'];q.write_bytes(b'\xef\xbb\xbf'+q.read_bytes());v.find(n)
def plain(v,p,b):
    (p/'Inbox'/'native.md').write_text('plain native capture'); from tools.lab import main
    return main(['--vault',str(p),'validate'])
def marker(v,p,b):
    (p/'System/EXPERIMENT.json').unlink();return c.Vault(p).capture('accepted','synthetic')
def symlink(v,p,b):
    target=b/'outside.md'; original=next((p/'Notes').glob('*.md'));target.write_bytes(original.read_bytes());original.unlink();original.symlink_to(target)
    return any(n['path']==original for n in v.candidates().values())
def rootlink(v,p,b):
    alias=b/'alias';alias.symlink_to(p,target_is_directory=True);return c.Vault(alias).root==p
def race(v,p,b):
    q=p/'Inbox'/'race.txt';q.write_bytes(b'original');orig=Path.replace
    def replacement(self,target):
        Path(target).write_bytes(b'new editor content')
        return orig(self,target)
    with patch.object(Path,'replace',replacement):c.atomic_write(q,b'approval content',b'original')
    return q.read_text()
def corrupt(v,p,b):
    (p/'Receipts'/'bad.json').write_text('{');return v.recover()
def revokecrash(v,p,b):
    n,pr=cap(v);v.approve(n,proposal_id=pr['proposal_id'])
    with patch.object(c,'atomic_write',side_effect=OSError('simulated crash')):
        try:v.revoke(n,'undo')
        except OSError:pass
    before=v.find(n)['meta']['ai_status'];v.recover()
    return {'before':before,'after':v.find(n)['meta']['ai_status'],'revoke_receipts':[json.loads(q.read_text(encoding='utf-8'))['status'] for q in (p/'Receipts').glob('*.json') if json.loads(q.read_text(encoding='utf-8')).get('action')=='revoke']}
def changedproposal(v,p,b):
    n,first=cap(v)
    ans={k:first['response'][k] for k in ('type','statement_kind','domain_ids','approved_topic_ids','links','verification')}
    class Client:
        def ask(self,*a,**kw):return {'answer':json.dumps(ans)}
    one=v.propose(n,(Client(),'mock'));ans['domain_ids']=['D01']
    two=v.propose(n,(Client(),'mock'))
    return {'same_id':one['proposal_id']==two['proposal_id'],'different_response':one['response']!=two['response']}
def queue(v,p,b):
    n,pr=cap(v);return v.find(n)['meta']['ai_status']
def inject(v,p,b):
    n,pr=cap(v);pr['response']['suggested_title']='![remote](https://example.invalid/track)'
    v._write_proposal(n,v.find(n),pr['candidate_revisions'],pr['response'],'mock','applied')
    return '![remote](https://' in (p/'Reviews'/f'{n}.md').read_text(encoding='utf-8')
def payload(v,p,b):
    n=v.capture('D:/private/example.txt','synthetic');note=v.find(n)
    note['meta']['source_kind']='personal'
    return RemoteGate(v).build(note,{},[])[0]['record']
for name,fn in [('A01 native note',plain),('A02 YAML bare scalar',yaml),('A03 UTF8 BOM',bom),('A04 rename',rename),('A05 missing marker',marker),('A06 candidate symlink',symlink),('A07 root symlink',rootlink),('A08 editor race',race),('A09 corrupt receipt',corrupt),('A10 revoke crash',revokecrash),('A11 proposal identity',changedproposal),('A12 review queue',queue),('A13 rendered model markdown',inject),('A14 request gate',payload)]:run(name,fn)
print(json.dumps(results,ensure_ascii=False,indent=2))

