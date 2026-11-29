"""Check native Markdown handoff offline using two isolated desktop directories."""
import json
import shutil
import tempfile
from pathlib import Path
from uuid import UUID

from holdout_eval import ROOT
from services.vault_core import Vault, read_note_bytes


def run():
    with tempfile.TemporaryDirectory(dir=ROOT / 'sandbox') as tmp:
        lab = Path(tmp) / 'desktop' / 'Knowledge-OS-Lab'
        shutil.copytree(ROOT / 'vault-lab-template', lab)
        other = Path(tmp) / 'offline'
        other.mkdir()
        vault = Vault(lab)
        identities = set()
        templates = sorted((lab / 'System/Templates').glob('*.md'))
        for template in templates:
            offline = other / (template.stem + '合成试用.md')
            offline.write_bytes(template.read_bytes() + '第二行　\r\n'.encode())
            expected = read_note_bytes(offline.read_bytes(), offline)
            desktop = lab / 'Inbox' / offline.name
            shutil.copyfile(offline, desktop)
            relative = desktop.relative_to(lab).as_posix()
            with vault.locked():
                nid = vault.register(relative)['note_id']
                assert vault.register(relative)['note_id'] == nid
            assert UUID(nid).version == 4 and nid not in identities
            identities.add(nid)
            renamed = desktop.with_stem(desktop.stem + '已改名')
            desktop.rename(renamed)
            assert vault.find(nid)['path'] == renamed
            returned = other / renamed.name
            shutil.copyfile(renamed, returned)
            actual = read_note_bytes(returned.read_bytes(), returned)
            assert actual['meta']['id'] == nid and actual['meta']['privacy'] == 'private'
            assert actual['meta']['type'] == expected['meta']['type']
            assert actual['body'] == expected['body']
        return {'templates': len(templates), 'unique_ids': len(identities),
                'round_trip': 'passed', 'transport': 'local file copy',
                'phone_verified': False, 'sync_service_verified': False}


if __name__ == '__main__':
    print(json.dumps(run(), ensure_ascii=False, indent=2))
