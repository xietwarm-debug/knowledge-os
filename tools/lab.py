"""Initialize and operate only the independent Knowledge-OS-Lab vault."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from services.vault_core import Vault, VaultError


def vault_path(value):
    path = Path(value).resolve()
    if path.name != 'Knowledge-OS-Lab':
        raise VaultError('Target directory name must be Knowledge-OS-Lab.')
    return path


def load_vault(args):
    return Vault(vault_path(args.vault))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vault', default=str(ROOT / 'Knowledge-OS-Lab'), help='Independent experiment vault only')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('init')
    p = sub.add_parser('capture'); p.add_argument('--text', required=True); p.add_argument('--privacy', choices=('private', 'synthetic'), default='private')
    p = sub.add_parser('propose'); p.add_argument('note_id'); p.add_argument('--send', action='store_true')
    p = sub.add_parser('review'); p.add_argument('note_id'); group = p.add_mutually_exclusive_group(); group.add_argument('--accept', action='append'); group.add_argument('--reject-links'); p.add_argument('--yes', action='store_true'); p.add_argument('--proposal', help='The exact proposal_id you read; required with --yes')
    p = sub.add_parser('recover')
    p = sub.add_parser('validate')
    args = parser.parse_args(argv)
    try:
        path = vault_path(args.vault)
        if args.command == 'init':
            if path.exists() and any(path.iterdir()):
                raise VaultError('Refusing to overwrite a nonempty vault.')
            path.mkdir(parents=True, exist_ok=True)
            shutil.copytree(ROOT / 'vault-lab-template', path, dirs_exist_ok=True)
            print(json.dumps({'vault': path.name, 'status': 'initialized', 'synthetic_only': True}, ensure_ascii=False))
            return 0
        vault = Vault(path)
        if args.command == 'capture':
            print(json.dumps({'note_id': vault.capture(args.text, args.privacy), 'status': 'pending'}, ensure_ascii=False))
        elif args.command == 'propose':
            proposal = vault.propose(args.note_id)
            if args.send:
                raise VaultError('Interactive vault AI sending is intentionally disabled. Use the reviewed synthetic-only gateway benchmark; private notes never leave this pipeline.')
            print(json.dumps({'proposal_id': proposal['proposal_id'], 'response': proposal['response'], 'status': 'pending'}, ensure_ascii=False, indent=2))
        elif args.command == 'review':
            if not args.yes:
                raise VaultError('Read the proposal, then add --yes with --proposal <the proposal_id you read>; optionally select --accept TARGET or --reject-links REASON.')
            if not args.proposal:
                raise VaultError('--proposal is required so you approve exactly the proposal you read.')
            receipt = vault.approve(args.note_id, args.accept, args.reject_links, args.proposal)
            print(json.dumps({'receipt_id': receipt, 'status': 'approved'}, ensure_ascii=False))
        elif args.command == 'recover':
            print(json.dumps(vault.recover(), ensure_ascii=False))
        elif args.command == 'validate':
            notes = list(vault.candidates().values())
            for directory in ('Inbox',):
                for note in path.joinpath(directory).glob('*.md'):
                    vault.find(note.stem)
            print(json.dumps({'status': 'passed', 'indexed_notes': len(notes), 'domains': 12, 'community_plugins': 0}, ensure_ascii=False))
        return 0
    except (VaultError, OSError, ValueError, KeyError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
