"""JSON bridge between the Obsidian plugin and the tested engine (protocol v2).

Security rules enforced here:
  * captured text arrives on STDIN, never argv, so private bodies do not appear
    in the process list;
  * capture defaults to `private` privacy (real notes are not synthetic);
  * an approval must name the `proposal_id` the human actually read — this bridge
    never regenerates a proposal on the approval path;
  * the four review outcomes are distinct: approve-all, approve-selected,
    approve-no-links (classification only) and reject-all. An empty selection can
    never degrade into "approve everything";
  * a conflict resolution must name the exact version digest the human reviewed.

Every command prints exactly one JSON object on stdout.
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
                                 safe_title, sha)

ACTIONS = ('approve-all', 'approve-selected', 'approve-no-links', 'reject', 'defer')
PRIVACY = ('private', 'synthetic')


def emit(payload):
    print(json.dumps(payload, ensure_ascii=False))


def domain_labels(vault, ids):
    table = {d['id']: d['label'] for d in vault.registry['domains']}
    return [{'id': i, 'label': table.get(i, i)} for i in ids]


def topic_labels(vault, ids):
    table = {t['id']: t['label'] for t in vault.registry['approved_topics']}
    return [{'id': i, 'label': table.get(i, i)} for i in ids]


def engine_for(note_meta):
    """Pick the classifier and decide whether private content may be processed.

    The trust boundary (P1-AI-3): a private note is only ever handed to a LOCAL
    model that the operator explicitly authorised with `trusts_private: true`
    AND that runs on this machine. Loopback alone is not enough, and the remote
    gateway can never be used for private content.
    """
    from services import model_adapter
    cfg = model_adapter.load_config(ROOT)
    try:
        built = model_adapter.build_client(cfg)
    except Exception:                       # noqa: BLE001 - a missing key is not an error
        # No usable model (absent key, unreachable config): fall back to the rule
        # engine instead of failing the whole review path.
        return None, False
    if not built:
        return None, False
    client, model = built
    local = (cfg or {}).get('local_model') or {}
    is_local = isinstance(client, model_adapter.LocalModelClient)
    allow_private = bool(
        is_local
        and local.get('trusts_private') is True
        and model_adapter.is_loopback(local.get('base_url') or '')
        and note_meta.get('privacy') == 'private')
    if note_meta.get('privacy') == 'private' and not allow_private:
        return None, False
    return (client, model), allow_private


def propose_note(vault, note_id):
    note = vault.find(note_id)
    remote, allow_private = engine_for(note['meta'])
    return vault.propose(note_id, remote, allow_private=allow_private)


def read_body():
    """Read the capture body from stdin without trimming it."""
    if sys.stdin is None or sys.stdin.isatty():
        return ''
    return sys.stdin.read()


# ------------------------------------------------------------------ commands
def cmd_capture(vault, args):
    body = read_body()
    title = None
    if getattr(args, 'structured', False):
        try:
            fields = json.loads(body)
        except ValueError:
            raise VaultError('记录格式有误。') from None
        if not isinstance(fields, dict) or not isinstance(fields.get('body'), str):
            raise VaultError('请填写正文。')
        title, body = fields.get('title'), fields['body']
    if not body or not body.strip():
        raise VaultError('Capture needs some text.')
    note_id = vault.capture(body, args.privacy, readable_name=True, title=title)
    return {'ok': True, 'note_id': note_id, 'privacy': args.privacy,
            'bytes': len(body.encode('utf-8')),
            'whitespace_preserved': True,
            'message': '已存入灵感收件箱（原文原样保留），可在审核面板处理。'}


def _pending_note_summary(vault, note_id, note, proposal):
    response = proposal['response']
    links = []
    for link in response['links']:
        try:
            target = vault.find(link['target_id'])
            title = safe_title(target)
            target_domains = target['meta']['domains']
        except VaultError:
            title, target_domains = '目标笔记已移动', []
        links.append({'target_id': link['target_id'],
                      'title': title,
                      'domains': domain_labels(vault, target_domains),
                      'relation': link['relation'],
                      'reason': link['reason']})
    return {
        'note_id': note_id,
        'title': safe_title(note),
        'suggested_title': response.get('suggested_title'),
        'privacy': note['meta']['privacy'],
        'excerpt': note['body'].decode('utf-8')[:300],
        'proposal_id': proposal.get('proposal_id'),
        'proposal_status': proposal.get('status'),
        'suggested_domains': domain_labels(vault, response['domain_ids']),
        'suggested_topics': topic_labels(vault, response['approved_topic_ids']),
        'suggested_links': links,
        'model_id': proposal.get('model_id'),
        'remote_status': proposal.get('remote_status'),
    }


def cmd_preview(vault, args):
    from services.vault_core import check_uuid
    import re
    check_uuid(args.journal)
    root = 'System/conflicts/' + args.journal
    meta = vault.read_json(vault.path(root + '/meta.json'))
    versions = []
    for role in ('current', 'original', 'intended'):
        choices = [o for o in meta.get('observations', []) if o.get('role') == role]
        if not choices:
            continue
        digest = choices[-1].get('sha', '')
        if not re.fullmatch(r'[a-f0-9]{64}', digest):
            raise VaultError('版本摘要无效。')
        data = vault.read_bytes(vault.path(f'{root}/versions/{digest}.bin'))
        if sha(data) != digest:
            raise VaultError('版本内容未通过校验。')
        versions.append({'role': role, 'text': data.decode('utf-8', errors='replace')})
    return {'ok': True, 'versions': versions}


def cmd_register(vault, args):
    relative = read_body()
    if not relative.startswith('Inbox/') or len(Path(relative).parts) != 2:
        raise VaultError('请选择灵感收件箱中的笔记。')
    with vault.locked():
        result = vault.register(relative, 'private')
    return {'ok': True, **result}


def cmd_pending(vault, args):
    """Queue view: pending, deferred, published and conflicts, with real counts."""
    queue = {'pending': [], 'deferred': [], 'published': [], 'conflicts': []}
    for note_id, path in vault._index_by_id().items():
        if getattr(args, 'note', None) and args.note != note_id:
            continue
        note = read_note_bytes(vault.read_bytes(path), path)
        status = note['meta']['ai_status']
        review_path = vault.path(f'Reviews/{note_id}.json')
        review = None
        if review_path.exists():
            try:
                review = json.loads(review_path.read_text(encoding='utf-8'))
            except ValueError:
                review = None
        bucket = ('published' if status == 'approved'
                  else 'deferred' if review and review.get('status') == 'deferred'
                  else 'pending' if status == 'pending' else None)
        if bucket is None:
            continue
        if bucket in ('pending', 'deferred'):
            try:
                proposal = vault.read_json(review_path) if review else None
            except VaultError:
                proposal = None
            if proposal is None:
                try:
                    proposal = propose_note(vault, note_id)
                except VaultError as exc:
                    queue[bucket].append({'note_id': note_id, 'title': safe_title(note),
                                          'privacy': note['meta']['privacy'],
                                          'error': str(exc)[:160]})
                    continue
            entry = _pending_note_summary(vault, note_id, note, proposal)
            entry['queue'] = bucket
            queue[bucket].append(entry)
        else:
            queue['published'].append({
                'note_id': note_id, 'title': safe_title(note),
                'privacy': note['meta']['privacy'],
                'domains': domain_labels(vault, note['meta']['domains']),
                'topics': topic_labels(vault, note['meta']['topics']),
                'related': note['meta'].get('related', []),
                'review_ref': note['meta'].get('review_ref')})
    conflicts_root = vault.conflict_root()
    if conflicts_root.exists():
        for entry in sorted(conflicts_root.iterdir()):
            meta_path = entry / 'meta.json'
            if not meta_path.exists():
                continue
            try:
                meta = json.loads(meta_path.read_text(encoding='utf-8'))
            except ValueError:
                continue
            if meta.get('resolutions') or (getattr(args, 'note', None) and args.note != meta.get('note_id')):
                continue
            queue['conflicts'].append({
                'journal_id': entry.name,
                'note_id': meta.get('note_id'),
                'note_relpath': meta.get('note_relpath'),
                'current_sha': meta.get('current_sha'),
                'reason': meta.get('reason'),
                'observations': [{'role': o['role'], 'sha': o['sha'], 'bytes': o['bytes']}
                                 for o in meta.get('observations') or []],
                'pending_observation': (entry / 'pending-observation.json').exists()})
    return {'ok': True,
            'count': sum(len(v) for v in queue.values()),
            'queue': queue,
            'items': queue['pending'],
            'counts': {k: len(v) for k, v in queue.items()}}


def cmd_propose(vault, args):
    """Generate (or refresh) a proposal. The UI must show this, then bind its id."""
    proposal = propose_note(vault, args.note)
    note = vault.find(args.note)
    summary = _pending_note_summary(vault, args.note, note, proposal)
    return {'ok': True, 'proposal': summary, 'proposal_id': proposal.get('proposal_id')}


def cmd_review(vault, args):
    if args.action not in ACTIONS + ('reopen',):
        raise VaultError(f'Unknown action {args.action!r}; expected one of {list(ACTIONS)}.')
    if args.action == 'reopen':
        vault.reopen(args.note)
        return {'ok': True, 'action': 'reopen', 'message': '已重新打开，请重新阅读后再审核。'}
    if not args.proposal:
        raise VaultError('审批必须带 --proposal：只能批准你实际看过的那份建议。')

    if args.action == 'defer':
        vault.defer(args.note, args.proposal)
        return {'ok': True, 'action': 'defer', 'message': '已标记稍后处理，建议保留不变。'}

    if args.action == 'reject':
        if not args.reason:
            raise VaultError('拒绝必须填写理由。')
        receipt = vault.reject(args.note, args.reason, proposal_id=args.proposal)
        return {'ok': True, 'action': 'reject', 'receipt_id': receipt, 'links_approved': 0,
                'message': '已拒绝全部建议，笔记保持原样未发布。'}

    accepted = None
    if args.action == 'approve-all':
        accepted = None                      # every suggested link
    elif args.action == 'approve-selected':
        targets = [t.strip() for t in (args.targets or '').split(',') if t.strip()]
        if not targets:
            raise VaultError('部分批准至少要选一条关联；若要只批准分类，请用 approve-no-links。')
        accepted = targets
    elif args.action == 'approve-no-links':
        accepted = []                        # classification only, explicitly zero links

    receipt = vault.approve(args.note, accepted=accepted, proposal_id=args.proposal)
    return {'ok': True, 'action': args.action, 'receipt_id': receipt,
            'links_approved': len(accepted) if accepted is not None else 'all'}


def cmd_revoke(vault, args):
    receipt = vault.revoke(args.note, args.reason)
    return {'ok': True, 'action': 'revoke', 'receipt_id': receipt, 'message': '已撤销，原文未变。'}


def cmd_resolve(vault, args):
    record = vault.resolve_conflict(args.journal, args.choice, expected_sha=args.expected_sha)
    return {'ok': True, 'action': 'resolve_conflict', 'record': record}


def _normalise(text):
    return ''.join(ch for ch in text.lower() if not ch.isspace())


def cmd_search(vault, args):
    needle = _normalise(args.query or '')
    hits = []
    for note_id, path in vault._index_by_id().items():
        note = read_note_bytes(vault.read_bytes(path), path)
        title = safe_title(note)
        body = note['body'].decode('utf-8')
        aliases = ' '.join(note['meta'].get('aliases') or [])
        if needle and needle in _normalise(title + body + aliases):
            hits.append({'note_id': note_id, 'title': title, 'excerpt': body[:160],
                         'aliases': note['meta'].get('aliases') or [],
                         'domains': domain_labels(vault, note['meta']['domains'])})
    return {'ok': True, 'query': args.query, 'count': len(hits), 'items': hits[:50]}


def cmd_stats(vault, args):
    index = vault._index_by_id()
    pending = 0
    for note_id, path in index.items():
        if read_note_bytes(vault.read_bytes(path), path)['meta']['ai_status'] != 'pending':
            continue
        review_path = vault.path(f'Reviews/{note_id}.json')
        if review_path.exists() and vault.read_json(review_path).get('status') == 'deferred':
            continue
        pending += 1
    return {'ok': True, 'notes': len(index), 'pending': pending,
            'pending_registrations': vault.pending_registrations(),
            'domains': len(vault.registry['domains']),
            'topics': len(vault.registry['approved_topics'])}


def cmd_engine(vault, args):
    """Report which classifier would run, without contacting anything (P1)."""
    from services import model_adapter
    cfg = model_adapter.load_config(ROOT)
    local = (cfg or {}).get('local_model') or {}
    remote = (cfg or {}).get('base_url')
    return {'ok': True,
            'rule_engine': {'available': True, 'model_id': 'local-controlled-rules-v1'},
            'local_model': {'configured': bool(local.get('base_url') and local.get('model')),
                            'base_url': local.get('base_url'),
                            'model': local.get('model'),
                            'flavor': local.get('flavor', 'openai'),
                            'trusts_private': bool(local.get('trusts_private')),
                            'loopback': model_adapter.is_loopback(local.get('base_url') or '')},
            'remote': {'configured': bool(remote), 'base_url': remote,
                       'model': ((cfg or {}).get('models') or {}).get('deepseek-flash'),
                       'synthetic_only': True},
            'active': 'rule_engine'}


def cmd_test_model(vault, args):
    """Connection test for the configured engine. Never sends note content."""
    from services import model_adapter
    cfg = model_adapter.load_config(ROOT)
    built = model_adapter.build_client(cfg)
    if not built:
        return {'ok': False, 'engine': 'rule_engine',
                'error': '未配置模型：当前使用本地规则引擎。'
                         '在 config/models.local.json 里配置后即可测试连接。'}
    client, model = built
    try:
        answer = client.ask(model, '只回复 OK 两个字母。', cap=8)
        return {'ok': True, 'engine': 'model', 'model': model,
                'reply': (answer.get('answer') or '')[:40]}
    except model_adapter.ModelAdapterError as exc:
        return {'ok': False, 'engine': 'model', 'model': model, 'error': str(exc)[:300]}
    except Exception as exc:                     # noqa: BLE001 - surface, never crash
        return {'ok': False, 'engine': 'model', 'model': model,
                'error': f'{type(exc).__name__}: {exc}'[:300]}


COMMANDS = {'preview': cmd_preview, 'register': cmd_register, 'capture': cmd_capture, 'pending': cmd_pending, 'propose': cmd_propose,
            'review': cmd_review, 'revoke': cmd_revoke, 'resolve': cmd_resolve,
            'search': cmd_search, 'stats': cmd_stats, 'engine': cmd_engine,
            'test-model': cmd_test_model}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--vault', default=str(ROOT / 'Knowledge-OS-Lab'))
    sub = parser.add_subparsers(dest='command', required=True)

    p = sub.add_parser('capture')
    p.add_argument('--structured', action='store_true')
    p.add_argument('--privacy', default='private', choices=list(PRIVACY))

    sub.add_parser('preview').add_argument('--journal', required=True)
    sub.add_parser('register')
    sub.add_parser('pending').add_argument('--note')

    p = sub.add_parser('propose')
    p.add_argument('--note', required=True)

    p = sub.add_parser('review')
    p.add_argument('--note', required=True)
    p.add_argument('--proposal', required=False, default=None)
    p.add_argument('--action', required=True,
                   choices=list(ACTIONS) + ['reopen'])
    p.add_argument('--targets', default=None)
    p.add_argument('--reason', default=None)

    p = sub.add_parser('revoke')
    p.add_argument('--note', required=True)
    p.add_argument('--reason', required=True)

    p = sub.add_parser('resolve')
    p.add_argument('--journal', required=True)
    p.add_argument('--choice', required=True, choices=['original', 'intended', 'current'])
    p.add_argument('--expected-sha', default=None,
                   help='the digest of the version the human actually reviewed')

    p = sub.add_parser('search')
    p.add_argument('--query', required=True)

    sub.add_parser('stats')
    sub.add_parser('engine')
    sub.add_parser('test-model')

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
