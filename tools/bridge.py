"""JSON bridge between the Obsidian plugin and the tested engine.

The plugin never re-implements classification or the approval gate: it calls one
of the commands below and renders the JSON. Everything here goes through the
same `Vault` API the tests exercise, so the safety rules cannot be bypassed by
the UI.

Every command prints exactly one JSON object on stdout.

    python tools/bridge.py --vault <path> capture --text "..." --privacy synthetic
    python tools/bridge.py --vault <path> pending
    python tools/bridge.py --vault <path> propose --note <uuid>
    python tools/bridge.py --vault <path> review --note <uuid> --accept-all
    python tools/bridge.py --vault <path> review --note <uuid> --accept <id,id>
    python tools/bridge.py --vault <path> review --note <uuid> --reject "理由"
    python tools/bridge.py --vault <path> review --note <uuid> --defer
    python tools/bridge.py --vault <path> search --query "现金流"
    python tools/bridge.py --vault <path> stats
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.vault_core import (Vault, VaultError, read_note_bytes,  # noqa: E402
                                 safe_title)


def emit(payload):
    print(json.dumps(payload, ensure_ascii=False))


def note_summary(vault, note_id):
    note = vault.find(note_id)
    return {'note_id': note_id,
            'title': safe_title(note),
            'privacy': note['meta']['privacy'],
            'ai_status': note['meta']['ai_status'],
            'domains': note['meta']['domains'],
            'related': note['meta'].get('related', []),
            'excerpt': note['body'].decode('utf-8')[:160]}


def cmd_capture(vault, args):
    if not args.text or not args.text.strip():
        raise VaultError('Capture needs some text.')
    note_id = vault.capture(args.text.strip(), args.privacy)
    return {'ok': True, 'note_id': note_id, 'privacy': args.privacy,
            'message': '已存入 Inbox，稍后可一键审核。'}


def cmd_pending(vault, args):
    """Notes waiting for review, with the suggestion already prepared."""
    items = []
    for note_id, path in vault._index_by_id().items():
        note = read_note_bytes(vault.read_bytes(path), path)
        if note['meta']['ai_status'] != 'pending':
            continue
        entry = {'note_id': note_id, 'title': safe_title(note),
                 'privacy': note['meta']['privacy'],
                 'excerpt': note['body'].decode('utf-8')[:200]}
        try:
            proposal = vault.propose(note_id)
            entry['proposal_id'] = proposal.get('proposal_id')
            entry['suggested_title'] = proposal['response'].get('suggested_title')
            entry['suggested_domains'] = proposal['response']['domain_ids']
            entry['suggested_topics'] = proposal['response']['approved_topic_ids']
            entry['suggested_links'] = [
                {'target_id': link['target_id'],
                 'title': safe_title(vault.find(link['target_id'])),
                 'relation': link['relation'],
                 'reason': link['reason']}
                for link in proposal['response']['links']]
            entry['model_id'] = proposal.get('model_id')
            entry['remote_status'] = proposal.get('remote_status')
        except VaultError as exc:
            entry['error'] = str(exc)[:160]
        items.append(entry)
    return {'ok': True, 'count': len(items), 'items': items}


def cmd_propose(vault, args):
    proposal = vault.propose(args.note)
    return {'ok': True, 'proposal': proposal['response'],
            'proposal_id': proposal.get('proposal_id'),
            'model_id': proposal.get('model_id'),
            'remote_status': proposal.get('remote_status'),
            'suggested_title': proposal['response'].get('suggested_title')}


def cmd_review(vault, args):
    proposal = vault.propose(args.note)          # refresh so the id matches content
    proposal_id = proposal.get('proposal_id')
    if args.defer:
        vault.defer(args.note, proposal_id)
        return {'ok': True, 'action': 'defer', 'message': '已标记稍后处理。'}
    if args.reject:
        receipt = vault.approve(args.note, reject_reason=args.reject, proposal_id=proposal_id)
        return {'ok': True, 'action': 'reject', 'receipt_id': receipt}
    if args.accept:
        accepted = [x.strip() for x in args.accept.split(',') if x.strip()]
        receipt = vault.approve(args.note, accepted=accepted, proposal_id=proposal_id)
        return {'ok': True, 'action': 'accept_selected', 'receipt_id': receipt}
    receipt = vault.approve(args.note, proposal_id=proposal_id)
    return {'ok': True, 'action': 'accept_all', 'receipt_id': receipt}


def _normalise(text):
    return ''.join(ch for ch in text.lower() if not ch.isspace())


def cmd_search(vault, args):
    """Chinese-friendly substring search over titles, bodies and aliases."""
    needle = _normalise(args.query or '')
    hits = []
    for note_id, path in vault._index_by_id().items():
        note = read_note_bytes(vault.read_bytes(path), path)
        title = safe_title(note)
        body = note['body'].decode('utf-8')
        aliases = ' '.join(note['meta'].get('aliases') or [])
        haystack = _normalise(title + body + aliases)
        if needle and needle in haystack:
            hits.append({'note_id': note_id, 'title': title,
                         'excerpt': body[:160],
                         'aliases': note['meta'].get('aliases') or []})
    return {'ok': True, 'query': args.query, 'count': len(hits), 'items': hits[:50]}


def cmd_stats(vault, args):
    index = vault._index_by_id()
    pending = [nid for nid, p in index.items()
               if read_note_bytes(vault.read_bytes(p), p)['meta']['ai_status'] == 'pending']
    return {'ok': True, 'notes': len(index), 'pending': len(pending),
            'pending_registrations': vault.pending_registrations(),
            'domains': len(vault.registry['domains']),
            'topics': len(vault.registry['approved_topics'])}


COMMANDS = {'capture': cmd_capture, 'pending': cmd_pending, 'propose': cmd_propose,
            'review': cmd_review, 'search': cmd_search, 'stats': cmd_stats}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--vault', default=str(ROOT / 'Knowledge-OS-Lab'))
    sub = parser.add_subparsers(dest='command', required=True)

    p = sub.add_parser('capture')
    p.add_argument('--text', required=True)
    p.add_argument('--privacy', default='synthetic', choices=['synthetic', 'private'])

    sub.add_parser('pending')

    p = sub.add_parser('propose')
    p.add_argument('--note', required=True)

    p = sub.add_parser('review')
    p.add_argument('--note', required=True)
    p.add_argument('--accept', default=None)
    p.add_argument('--accept-all', action='store_true')
    p.add_argument('--reject', default=None)
    p.add_argument('--defer', action='store_true')

    p = sub.add_parser('search')
    p.add_argument('--query', required=True)

    sub.add_parser('stats')

    args = parser.parse_args()
    try:
        vault = Vault(Path(args.vault))
        emit(COMMANDS[args.command](vault, args))
        return 0
    except VaultError as exc:
        emit({'ok': False, 'error': str(exc)[:300]})
        return 2
    except OSError as exc:
        emit({'ok': False, 'error': f'{type(exc).__name__}: {exc}'[:300]})
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
