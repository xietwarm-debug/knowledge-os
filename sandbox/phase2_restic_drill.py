"""Exercise a local encrypted restic repository using only the synthetic template."""
import argparse
import json
import os
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

from verify_lab_delivery import ROOT, manifest, semantic_checks
from services.asset_registry import AssetRegistry
from services.vault_core import Vault, read_note_bytes


def seed_asset(source):
    registry = AssetRegistry(source)
    shelf = source / 'SyntheticAssets' / '书架'
    shelf.mkdir(parents=True)
    (shelf / '合成读本.txt').write_text('恢复演练合成材料', encoding='utf-8')
    registry.bind_root('fixture', '书架')
    work = registry.create_work('合成读本', '恢复演练', '书籍')
    asset = registry.register(work, 'fixture', '合成读本.txt', '初版')
    registry.create_source(asset, '备份演练来源.md')
    return work, asset


def verify_restored_asset(restored, work_id, asset_id):
    registry = AssetRegistry(restored)
    doc = registry.load()
    asset = doc['assets'][asset_id]
    source = restored / 'Sources' / '备份演练来源.md'
    ref = read_note_bytes(source.read_bytes(), source)['meta']['source_ref']
    location, = [loc for loc in doc['locations'] if loc['asset_id'] == asset_id]
    state, digest, size = registry.observe(location['root_id'], location['relative_path'])
    if (ref != 'asset:' + asset_id or asset['work_id'] != work_id
            or doc['works'][work_id]['title'] != '合成读本'
            or (state, digest, size) != ('available', asset['sha256'], asset['bytes'])):
        raise RuntimeError('恢复后的来源卡、作品、资产及可读文件未形成一致的引用链。')


def drill(executable):
    binary = shutil.which(executable)
    if not binary:
        raise RuntimeError('请通过 --restic 指定已验证的 restic 可执行文件。')
    binary = str(Path(binary).resolve())
    version = subprocess.check_output([binary, 'version'], text=True).strip()
    with tempfile.TemporaryDirectory(dir=ROOT / 'sandbox') as directory:
        work = Path(directory)
        source = work / 'data' / 'Knowledge-OS-Lab'
        shutil.copytree(ROOT / 'vault-lab-template', source)
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('RESTIC_')}
        env.update(RESTIC_PASSWORD=secrets.token_urlsafe(48), TEMP=str(work), TMP=str(work),
                   TMPDIR=str(work))
        args = [binary, '--no-cache', '--repo', str(work / 'repository')]

        def run(*commands):
            return subprocess.run(args + list(commands), cwd=source.parent, env=env,
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding='utf-8', check=True).stdout

        run('init')
        vault = Vault(source)
        snapshots = []
        asset_ids = None
        for generation in (1, 2):
            if generation == 2:
                note_id = vault.capture('合成演练：现金流与回款账期。', 'synthetic')
                proposal = vault.propose(note_id)
                vault.approve(note_id, proposal_id=proposal['proposal_id'])
                if not vault.find(note_id)['meta'].get('related'):
                    raise RuntimeError('演练笔记缺少预期关联。')
                asset_ids = seed_asset(source)
            expected = manifest(source)
            semantics = semantic_checks(source)
            if semantics['problems']:
                raise ValueError(semantics)
            run('backup', '--host', 'knowledge-os-lab', '--tag', f'g{generation}', source.name)
            saved, = json.loads(run('snapshots', '--json', '--tag', f'g{generation}'))
            snapshots.append((saved['id'], expected, semantics, asset_ids))

        run('check', '--read-data')
        wrong = subprocess.run(args + ['snapshots'], cwd=work,
                               env={**env, 'RESTIC_PASSWORD': secrets.token_urlsafe(48)},
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
        if wrong.returncode != 12:
            raise RuntimeError(f'错误口令应产生鉴权错误，实际退出码 {wrong.returncode}。')
        results = []
        for generation, (snapshot, expected, semantics, asset_ids) in enumerate(snapshots, 1):
            target = work / f'restored-{generation}'
            run('restore', snapshot, '--verify', '--target', str(target))
            restored = target / source.name
            if manifest(restored) != expected or semantic_checks(restored) != semantics:
                raise RuntimeError(f'快照 {generation} 的逐文件或语义校验失败。')
            if asset_ids:
                verify_restored_asset(restored, *asset_ids)
            results.append({'generation': generation, 'snapshot': snapshot, 'files': len(expected),
                            'sha256_all_equal': True, 'semantics': semantics,
                            'restored_asset_chains_verified': int(asset_ids is not None)})
        return {'tool': version, 'repository': 'local ephemeral encrypted repository',
                'check_read_data': True, 'wrong_password_exit_code': wrong.returncode,
                'snapshots_restored_to_separate_directories': results}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--restic', default='restic')
    print(json.dumps(drill(parser.parse_args().restic), ensure_ascii=False, indent=2))
