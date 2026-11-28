"""R1 evidence: print SHA-256 before/after for each interruption mode."""
import sys, json, shutil, tempfile
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services import vault_core as c
from services.vault_core import Vault, sha

def scenario(name, mutator):
    with tempfile.TemporaryDirectory(dir=ROOT / 'sandbox') as t:
        p = Path(t) / 'Knowledge-OS-Lab'
        shutil.copytree(ROOT / 'vault-lab-template', p)
        v = Vault(p)
        nid = v.capture('原始正文 original body', 'synthetic')
        note = v.find(nid)
        before_sha = sha(note['bytes'])
        before_len = len(note['bytes'])
        pr = v.propose(nid)
        real = c.atomic_write
        def patched(path, data, expected=None):
            if Path(path) == note['path']:
                return mutator(note['path'], data, real, path, data, expected)
            return real(path, data, expected)
        try:
            with patch.object(c, 'atomic_write', patched):
                v.approve(nid, proposal_id=pr['proposal_id'])
        except OSError:
            pass
        corrupted_len = note['path'].stat().st_size
        corrupted_sha = sha(note['path'].read_bytes())
        result = v.recover()
        after_sha = sha(note['path'].read_bytes())
        after_len = note['path'].stat().st_size
        print(json.dumps({'case': name, 'before_sha256': before_sha[:16], 'before_bytes': before_len,
                          'corrupt_sha256': corrupted_sha[:16], 'corrupt_bytes': corrupted_len,
                          'after_sha256': after_sha[:16], 'after_bytes': after_len,
                          'byte_identical': after_sha == before_sha,
                          'recovered_from_journal': result['recovered_from_journal'],
                          'journals_reapplied': result['journals_reapplied'],
                          'journals_completed': result['journals_completed']}, ensure_ascii=False))

def half_write(path, data, real, *a, **k):
    Path(path).write_bytes(data[:8])
    raise OSError('half write')

def truncate_zero(path, data, real, *a, **k):
    Path(path).write_bytes(b'')
    raise OSError('truncate')

def write_then_raise(path, data, real, p2, d2, e2):
    real(p2, d2, e2)
    raise OSError('raised after write')

for nm, fn in (('half-write', half_write), ('truncate-to-zero', truncate_zero), ('write-then-raise', write_then_raise)):
    scenario(nm, fn)
