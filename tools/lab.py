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
from services.vault_core import Vault, VaultError, read_note_bytes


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
    p = sub.add_parser('propose'); p.add_argument('note_id'); p.add_argument('--send', action='store_true'); p.add_argument('--model', default='deepseek-flash', help='Configured gateway alias for --send')
    p = sub.add_parser('review'); p.add_argument('note_id'); group = p.add_mutually_exclusive_group(); group.add_argument('--accept', action='append'); group.add_argument('--reject-links'); p.add_argument('--yes', action='store_true'); p.add_argument('--proposal', help='The exact proposal_id you read; required with --yes')
    p = sub.add_parser('defer'); p.add_argument('note_id'); p.add_argument('--proposal', required=True)
    p = sub.add_parser('reopen'); p.add_argument('note_id')
    p = sub.add_parser('revoke'); p.add_argument('note_id'); p.add_argument('--reason', required=True); p.add_argument('--yes', action='store_true')
    p = sub.add_parser('register'); p.add_argument('relative', help='Inbox/<file>.md written natively in Obsidian'); p.add_argument('--privacy', choices=('private', 'synthetic'), default='private')
    p = sub.add_parser('recover')
    sub.add_parser('relink')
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
            remote = None
            if args.send:
                from tools.gateway import Client, config, model_id, secret
                cfg, key = config(), secret()
                remote = (Client(cfg, key), model_id(cfg, args.model))
            proposal = vault.propose(args.note_id, remote)
            print(json.dumps({'proposal_id': proposal['proposal_id'], 'model_id': proposal.get('model_id'),
                              'remote_status': proposal.get('remote_status'), 'remote_error': proposal.get('remote_error'),
                              'response': proposal['response'], 'status': proposal['status']}, ensure_ascii=False, indent=2))
        elif args.command == 'review':
            if not args.yes:
                raise VaultError('Read the proposal, then add --yes with --proposal <the proposal_id you read>; optionally select --accept TARGET or --reject-links REASON.')
            if not args.proposal:
                raise VaultError('--proposal is required so you approve exactly the proposal you read.')
            receipt = vault.approve(args.note_id, args.accept, args.reject_links, args.proposal)
            print(json.dumps({'receipt_id': receipt, 'status': 'approved'}, ensure_ascii=False))
        elif args.command == 'defer':
            print(json.dumps(vault.defer(args.note_id, args.proposal), ensure_ascii=False))
        elif args.command == 'reopen':
            print(json.dumps(vault.reopen(args.note_id), ensure_ascii=False))
        elif args.command == 'revoke':
            if not args.yes:
                raise VaultError('Read the note, then add --yes to revoke the applied approval.')
            print(json.dumps({'receipt_id': vault.revoke(args.note_id, args.reason), 'status': 'revoked'}, ensure_ascii=False))
        elif args.command == 'register':
            print(json.dumps(vault.register(args.relative, args.privacy), ensure_ascii=False))
        elif args.command == 'recover':
            print(json.dumps(vault.recover(), ensure_ascii=False))
        elif args.command == 'relink':
            print(json.dumps(vault.relink(), ensure_ascii=False))
        elif args.command == 'validate':
            # F12: report what was actually checked, not fixed numbers.
            notes = list(vault.candidates().values())
            inbox_total = inbox_unregistered = 0
            for p in sorted(path.joinpath('Inbox').glob('*.md')):
                inbox_total += 1
                try:
                    note = read_note_bytes(vault.read_bytes(p), p)
                    if not isinstance(note['meta'].get('id'), str):
                        inbox_unregistered += 1
                except VaultError:
                    inbox_unregistered += 1
            plugin_file = path / '.obsidian' / 'community-plugins.json'
            plugins = json.loads(plugin_file.read_text(encoding='utf-8')) if plugin_file.exists() else None
            enabled = list(plugins or [])
            bundled = [p for p in enabled if p == 'knowledge-os']
            third_party = [p for p in enabled if p != 'knowledge-os']
            receipts = []
            for q in (path / 'Receipts').glob('*.json'):
                try:
                    receipts.append(json.loads(q.read_text(encoding='utf-8')))
                except ValueError:
                    receipts.append({'status': 'corrupt'})
            print(json.dumps({'status': 'passed', 'indexed_notes': len(notes), 'domains': len(vault.registry['domains']),
                              'topics': len(vault.registry['approved_topics']),
                              'community_plugins': len(third_party),
                              'bundled_plugins': bundled,
                              'third_party_plugins': third_party,
                              'inbox_files': inbox_total, 'inbox_unregistered': inbox_unregistered,
                              'pending_registrations': vault.pending_registrations(),
                              'receipts': {'total': len(receipts), 'applied': sum(r.get('status') == 'applied' for r in receipts),
                                           'pending': sum(r.get('status') == 'pending' for r in receipts),
                                           'stale': sum(r.get('status') == 'stale' for r in receipts),
                                           'corrupt': sum(r.get('status') == 'corrupt' for r in receipts)},
                              'unfinished_journals': len(list((path / 'System' / 'journal').glob('*.json')))
                              if (path / 'System' / 'journal').exists() else 0,
                              'unresolved_conflicts': sorted(p.name for p in (path / 'System' / 'conflicts').iterdir()
                                                             if p.is_dir()) if (path / 'System' / 'conflicts').exists() else [],
                              'checked': ['Inbox', 'Notes', 'Sources', 'System/taxonomy.json', 'System/EXPERIMENT.json',
                                          'Receipts', 'System/journal'],
                              'not_checked': ['Bases views (GUI)', 'Backlinks resolution (GUI)'],
                              'meaning': 'structural inventory only; unregistered files are queued, not a working loop'}, ensure_ascii=False))
        return 0
    except (VaultError, OSError, ValueError, KeyError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
