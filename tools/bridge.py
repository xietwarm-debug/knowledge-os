"""JSON bridge between the Obsidian plugin and the tested engine (protocol v2+).

Security rules enforced here:
  * captured text and edit payloads arrive on STDIN, never argv, so private
    bodies do not appear in the process list;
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

from services import library_service, taxonomy_service  # noqa: E402
from services.vault_core import (Vault, VaultError, read_note_bytes,  # noqa: E402
                                 safe_title, sha)
from tools import backup as backup_tool  # noqa: E402

ACTIONS = ('approve-all', 'approve-selected', 'approve-no-links', 'reject', 'defer')
PRIVACY = ('private', 'synthetic')
TYPE_LABELS = {'idea': '灵感', 'question': '问题', 'concept': '概念', 'source': '资料', 'research': '研究'}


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
    """Read the capture/payload body from stdin without trimming it."""
    if sys.stdin is None or sys.stdin.isatty():
        return ''
    return sys.stdin.read()


def read_json_stdin():
    raw = read_body()
    if not raw.strip():
        return {}
    try:
        obj = json.loads(raw)
    except ValueError:
        raise VaultError('输入 JSON 格式无效。') from None
    if not isinstance(obj, dict):
        raise VaultError('输入数据必须是对象。')
    return obj


# ------------------------------------------------------------------ commands
def cmd_capture(vault, args):
    body = read_body()
    title = None
    note_type = None
    if getattr(args, 'structured', False):
        try:
            fields = json.loads(body)
        except ValueError:
            raise VaultError('记录格式有误。') from None
        if not isinstance(fields, dict) or not isinstance(fields.get('body'), str):
            raise VaultError('请填写正文。')
        title, body = fields.get('title'), fields['body']
        note_type = fields.get('type')
    if not body or not body.strip():
        raise VaultError('Capture needs some text.')
    note_id = vault.capture(body, args.privacy, readable_name=True, title=title)
    if note_type in ('idea', 'question', 'concept', 'research') and note_type != 'idea':
        vault.update_metadata(note_id, {'type': note_type}, reason='捕获时指定类型')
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
        'suggested_type': response.get('type', 'idea'),
        'privacy': note['meta']['privacy'],
        'excerpt': note['body'].decode('utf-8')[:300],
        'proposal_id': proposal.get('proposal_id'),
        'proposal_status': proposal.get('status'),
        'suggested_domains': domain_labels(vault, response['domain_ids']),
        'suggested_topics': topic_labels(vault, response['approved_topic_ids']),
        'suggested_links': links,
        'model_id': proposal.get('model_id'),
        'remote_status': proposal.get('remote_status'),
        'remote_error': proposal.get('remote_error'),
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
                'type': note['meta']['type'],
                'type_label': TYPE_LABELS.get(note['meta']['type'], '笔记'),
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
        accepted = None
    elif args.action == 'approve-selected':
        targets = [t.strip() for t in (args.targets or '').split(',') if t.strip()]
        if not targets:
            raise VaultError('部分批准至少要选一条关联；若要只批准分类，请用 approve-no-links。')
        accepted = targets
    elif args.action == 'approve-no-links':
        accepted = []

    receipt = vault.approve(args.note, accepted=accepted, proposal_id=args.proposal)
    return {'ok': True, 'action': args.action, 'receipt_id': receipt,
            'links_approved': len(accepted) if accepted is not None else 'all'}


def cmd_approve_edited(vault, args):
    payload = read_json_stdin()
    receipt = vault.approve_with_overrides(
        args.note,
        args.proposal,
        domains=payload.get('domains'),
        topics=payload.get('topics'),
        kind=payload.get('type'),
        title=payload.get('title'),
        accepted_links=payload.get('accepted_links'),
    )
    return {'ok': True, 'action': 'approve-edited', 'receipt_id': receipt, 'message': '已按你的修改保存分类与关联。'}


def cmd_revoke(vault, args):
    receipt = vault.revoke(args.note, args.reason)
    return {'ok': True, 'action': 'revoke', 'receipt_id': receipt, 'message': '已撤销，原文未变。'}


def cmd_resolve(vault, args):
    record = vault.resolve_conflict(args.journal, args.choice, expected_sha=args.expected_sha)
    return {'ok': True, 'action': 'resolve_conflict', 'record': record}


def _normalise(text):
    return ''.join(ch for ch in str(text or '').lower() if not ch.isspace())


def cmd_search(vault, args):
    needle = _normalise(args.query or '')
    filter_type = getattr(args, 'type', None)
    filter_domain = getattr(args, 'domain', None)
    filter_topic = getattr(args, 'topic', None)
    domain_map = {d['id']: d['label'] for d in vault.registry['domains']}
    topic_map = {t['id']: t['label'] for t in vault.registry['approved_topics']}
    hits = []
    for note_id, path in vault._index_by_id().items():
        note = read_note_bytes(vault.read_bytes(path), path)
        meta = note['meta']
        if filter_type and meta.get('type') != filter_type:
            continue
        if filter_domain and filter_domain not in (meta.get('domains') or []):
            continue
        if filter_topic and filter_topic not in (meta.get('topics') or []):
            continue
        title = safe_title(note)
        body = note['body'].decode('utf-8', errors='replace')
        aliases = ' '.join(meta.get('aliases') or [])
        dom_text = ' '.join(domain_map.get(d, '') for d in (meta.get('domains') or []))
        top_text = ' '.join(topic_map.get(t, '') for t in (meta.get('topics') or []))
        hay = _normalise(title + body + aliases + dom_text + top_text)
        if not needle or needle in hay:
            score = 0
            if needle:
                if needle in _normalise(title):
                    score += 10
                if needle in _normalise(aliases):
                    score += 6
                if needle in _normalise(top_text):
                    score += 4
                if needle in _normalise(body):
                    score += 2
            hits.append({
                'note_id': note_id,
                'title': title,
                'path': path.relative_to(vault.root).as_posix(),
                'type': meta.get('type', 'idea'),
                'type_label': TYPE_LABELS.get(meta.get('type', 'idea'), '笔记'),
                'ai_status': meta.get('ai_status', 'pending'),
                'excerpt': body.strip()[:160],
                'aliases': meta.get('aliases') or [],
                'domains': domain_labels(vault, meta['domains']),
                'topics': topic_labels(vault, meta['topics']),
                '_score': score,
            })
    hits.sort(key=lambda x: (-x['_score'], x['title']))
    for h in hits:
        h.pop('_score', None)
    return {'ok': True, 'query': args.query, 'count': len(hits), 'items': hits[:60]}


def cmd_stats(vault, args):
    index = vault._index_by_id()
    pending = 0
    by_type = {k: 0 for k in TYPE_LABELS}
    projects = 0
    used_topics = set()
    for note_id, path in index.items():
        note = read_note_bytes(vault.read_bytes(path), path)
        meta = note['meta']
        t = meta.get('type', 'idea')
        by_type[t] = by_type.get(t, 0) + 1
        if meta.get('workspace_role') == 'project' or meta.get('project_status'):
            projects += 1
        used_topics.update(meta.get('topics') or [])
        if meta['ai_status'] != 'pending':
            continue
        review_path = vault.path(f'Reviews/{note_id}.json')
        if review_path.exists() and vault.read_json(review_path).get('status') == 'deferred':
            continue
        pending += 1
    active_topics = [t for t in vault.registry['approved_topics'] if t.get('status', 'active') != 'deprecated']
    personal_topics = sum(1 for t in active_topics if t.get('origin') == 'personal' or t['id'] in used_topics)
    return {
        'ok': True,
        'vault_name': vault.root.name,
        'vault_mode': getattr(vault, 'mode', 'lab'),
        'notes': len(index),
        'pending': pending,
        'by_type': by_type,
        'projects': projects,
        'archived': len(vault.list_archived()),
        'pending_registrations': vault.pending_registrations(),
        'domains': len(vault.registry['domains']),
        'topics': len(active_topics),
        'personal_topics': personal_topics,
        'staging_topics': sum(1 for s in (vault.registry.get('staging_topics') or []) if s.get('status') == 'pending'),
    }


def cmd_engine(vault, args):
    """Report which classifier would run, without contacting anything (P1)."""
    from services import model_adapter
    cfg = model_adapter.load_config(ROOT)
    local = (cfg or {}).get('local_model') or {}
    remote = (cfg or {}).get('base_url')
    local_ok = bool(local.get('base_url') and local.get('model'))
    local_loopback = model_adapter.is_loopback(local.get('base_url') or '')
    local_trusts = bool(local.get('trusts_private'))
    active = 'local_model' if local_ok else 'rule_engine'
    if local_ok and local_loopback and local_trusts:
        status_label = f'本地模型已就绪（{local.get("model")} · 已授权处理私人笔记）'
    elif local_ok:
        status_label = f'本地模型已配置（{local.get("model")} · 私人笔记自动降级为本地规则）'
    elif remote:
        status_label = '本地规则引擎（离线可用；远程反代仅用于合成测试）'
    else:
        status_label = '本地规则引擎（离线可用，不依赖外部模型）'
    return {'ok': True,
            'rule_engine': {'available': True, 'model_id': 'local-controlled-rules-v1'},
            'local_model': {'configured': local_ok,
                            'base_url': local.get('base_url'),
                            'model': local.get('model'),
                            'flavor': local.get('flavor', 'openai'),
                            'trusts_private': local_trusts,
                            'loopback': local_loopback},
            'remote': {'configured': bool(remote), 'base_url': remote,
                       'model': ((cfg or {}).get('models') or {}).get('deepseek-flash'),
                       'synthetic_only': True},
            'active': active,
            'status_label': status_label}


def cmd_save_model_config(vault, args):
    """Update local_model section in git-ignored config/models.local.json without touching keys."""
    from services import model_adapter
    payload = read_json_stdin()
    cfg_path = ROOT / 'config' / 'models.local.json'
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
    else:
        cfg = json.loads((ROOT / 'config' / 'models.example.json').read_text(encoding='utf-8'))
    local = dict(cfg.get('local_model') or {})
    if 'base_url' in payload:
        local['base_url'] = str(payload['base_url'] or '').strip() or None
    if 'model' in payload:
        local['model'] = str(payload['model'] or '').strip() or None
    if 'flavor' in payload and payload['flavor'] in ('ollama', 'openai'):
        local['flavor'] = payload['flavor']
    if 'trusts_private' in payload:
        want = bool(payload['trusts_private'])
        if want and not model_adapter.is_loopback(local.get('base_url') or ''):
            raise VaultError('仅本机回环地址（127.0.0.1 / localhost）的本地模型才允许授权处理私人笔记。')
        local['trusts_private'] = want
    cfg['local_model'] = local
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return cmd_engine(vault, args)


def cmd_test_model(vault, args):
    """Connection test for the configured engine. Never sends note content."""
    from services import model_adapter
    cfg = model_adapter.load_config(ROOT)
    try:
        built = model_adapter.build_client(cfg)
    except Exception as exc:                     # noqa: BLE001
        return {'ok': False, 'engine': 'rule_engine', 'error': str(exc)[:300]}
    if not built:
        return {'ok': False, 'engine': 'rule_engine',
                'error': '未配置模型：当前使用本地规则引擎。在设置或 config/models.local.json 配置后即可测试连接。'}
    client, model = built
    try:
        answer = client.ask(model, '只回复 OK 两个字母。', cap=8)
        return {'ok': True, 'engine': 'model', 'model': model,
                'reply': (answer.get('answer') or '')[:40]}
    except model_adapter.ModelAdapterError as exc:
        return {'ok': False, 'engine': 'model', 'model': model, 'error': str(exc)[:300]}
    except Exception as exc:                     # noqa: BLE001
        return {'ok': False, 'engine': 'model', 'model': model,
                'error': f'{type(exc).__name__}: {exc}'[:300]}


# ------------------------------------------------ unified note management
def cmd_create_note(vault, args):
    p = read_json_stdin()
    res = vault.create_note(
        p.get('title', ''),
        p.get('body', ''),
        kind=p.get('type', 'concept'),
        domains=p.get('domains') or [],
        topics=p.get('topics') or [],
        privacy=p.get('privacy', 'private'),
        folder=p.get('folder'),
        extra_meta=p.get('extra_meta'),
    )
    return {'ok': True, **res}


def cmd_note_detail(vault, args):
    note = vault.find(args.note, include_archived=True)
    meta = note['meta']
    links = vault.note_links(args.note)
    result = {
        'ok': True,
        'note_id': args.note,
        'title': safe_title(note),
        'path': note['path'].relative_to(vault.root).as_posix(),
        'type': meta.get('type', 'idea'),
        'type_label': TYPE_LABELS.get(meta.get('type', 'idea'), '笔记'),
        'domains': domain_labels(vault, meta.get('domains') or []),
        'topics': topic_labels(vault, meta.get('topics') or []),
        'aliases': list(meta.get('aliases') or []),
        'ai_status': meta.get('ai_status', 'pending'),
        'understanding': meta.get('understanding', 'not_assessed'),
        'verification': meta.get('verification', 'unverified'),
        'reading_status': meta.get('reading_status'),
        'material_type': meta.get('material_type'),
        'author': meta.get('author'),
        'project_status': meta.get('project_status'),
        'workspace_role': meta.get('workspace_role'),
        'archived': bool(meta.get('archived')),
        'privacy': meta.get('privacy', 'private'),
        'outgoing': links['outgoing'],
        'backlinks': links['backlinks'],
    }
    if meta.get('type') == 'source':
        result['material'] = library_service.resolve_material(vault, note_id=args.note)
    return result


def cmd_update_note(vault, args):
    changes = read_json_stdin()
    res = vault.update_metadata(args.note, changes, reason=changes.get('reason', '手动整理'))
    return {'ok': True, **res}


def cmd_rename_note(vault, args):
    payload = read_json_stdin()
    res = vault.rename_note(args.note, payload.get('title', ''))
    return {'ok': True, **res}


def cmd_link_add(vault, args):
    res = vault.add_link(args.note, args.target, relation=args.relation, reason=args.reason)
    return {'ok': True, **res}


def cmd_link_remove(vault, args):
    res = vault.remove_link(args.note, args.target)
    return {'ok': True, **res}


def cmd_archive_note(vault, args):
    return {'ok': True, **vault.archive_note(args.note)}


def cmd_unarchive_note(vault, args):
    return {'ok': True, **vault.unarchive_note(args.note)}


def cmd_list_archived(vault, args):
    items = vault.list_archived()
    for item in items:
        item['type_label'] = TYPE_LABELS.get(item['type'], '笔记')
        item['domains'] = domain_labels(vault, item['domains'])
        item['topics'] = topic_labels(vault, item['topics'])
    return {'ok': True, 'count': len(items), 'items': items}


# ---------------------------------------------- world map & taxonomy cmds
def cmd_domains(vault, args):
    return taxonomy_service.list_domains(vault)


def cmd_topics(vault, args):
    return taxonomy_service.list_topics(
        vault, domain=args.domain, facet=args.facet, query=args.query,
        origin=args.origin, include_deprecated=args.include_deprecated)


def cmd_topic_detail(vault, args):
    return taxonomy_service.topic_detail(vault, args.topic)


def cmd_topic_suggest(vault, args):
    p = read_json_stdin()
    return taxonomy_service.suggest_topic(
        vault,
        label=p.get('label', ''),
        facet_kind=p.get('facet_kind', 'concept'),
        domains=p.get('domains') or [],
        aliases=p.get('aliases') or [],
        scope_note=p.get('scope_note', ''),
        broader=p.get('broader') or [],
        related=p.get('related') or [],
        reason=p.get('reason', ''),
        source_note_id=p.get('source_note_id'),
    )


def cmd_topic_approve(vault, args):
    overrides = read_json_stdin() if getattr(args, 'with_overrides', False) else {}
    return taxonomy_service.approve_staged_topic(vault, args.proposal, overrides=overrides)


def cmd_topic_reject(vault, args):
    return taxonomy_service.reject_staged_topic(vault, args.proposal, reason=args.reason or '')


def cmd_topic_create(vault, args):
    p = read_json_stdin()
    return taxonomy_service.create_topic(
        vault,
        label=p.get('label', ''),
        facet_kind=p.get('facet_kind', 'concept'),
        domains=p.get('domains') or [],
        aliases=p.get('aliases') or [],
        triggers=p.get('triggers') or [],
        negative=p.get('negative') or [],
        scope_note=p.get('scope_note', ''),
        broader=p.get('broader') or [],
        related=p.get('related') or [],
        origin=p.get('origin', 'personal'),
    )


def cmd_topic_update(vault, args):
    p = read_json_stdin()
    return taxonomy_service.update_topic(vault, args.topic, p)


def cmd_topic_deprecate(vault, args):
    targets = [x.strip() for x in (args.replaced_by or '').split(',') if x.strip()]
    return taxonomy_service.deprecate_topic(vault, args.topic, replaced_by=targets)


# --------------------------------------------------- private library cmds
def cmd_library_list(vault, args):
    return library_service.list_materials(
        vault, material_type=args.material_type, reading_status=args.reading_status, query=args.query)


def cmd_library_register(vault, args):
    p = read_json_stdin()
    return library_service.register_material(
        vault,
        title=p.get('title', ''),
        material_type=p.get('material_type', 'pdf_ebook'),
        author=p.get('author', ''),
        source_location=p.get('source_location', ''),
        domains=p.get('domains') or [],
        topics=p.get('topics') or [],
        reading_status=p.get('reading_status', 'unread'),
        notes=p.get('notes', ''),
        privacy=p.get('privacy', 'private'),
    )


def cmd_library_open(vault, args):
    return library_service.resolve_material(vault, note_id=args.note)


# ----------------------------------------------------------- backup cmds
def cmd_backup_create(vault, args):
    return backup_tool.create_backup(vault.root, output_dir=args.output_dir)


def cmd_backup_list(vault, args):
    return backup_tool.list_backups(backup_dir=args.backup_dir)


def cmd_backup_restore(vault, args):
    return backup_tool.restore_backup(args.archive, args.target)


COMMANDS = {
    'preview': cmd_preview,
    'register': cmd_register,
    'capture': cmd_capture,
    'pending': cmd_pending,
    'propose': cmd_propose,
    'review': cmd_review,
    'approve-edited': cmd_approve_edited,
    'revoke': cmd_revoke,
    'resolve': cmd_resolve,
    'search': cmd_search,
    'stats': cmd_stats,
    'engine': cmd_engine,
    'save-model-config': cmd_save_model_config,
    'test-model': cmd_test_model,
    'create-note': cmd_create_note,
    'note-detail': cmd_note_detail,
    'update-note': cmd_update_note,
    'rename-note': cmd_rename_note,
    'link-add': cmd_link_add,
    'link-remove': cmd_link_remove,
    'archive-note': cmd_archive_note,
    'unarchive-note': cmd_unarchive_note,
    'list-archived': cmd_list_archived,
    'domains': cmd_domains,
    'topics': cmd_topics,
    'topic-detail': cmd_topic_detail,
    'topic-suggest': cmd_topic_suggest,
    'topic-approve': cmd_topic_approve,
    'topic-reject': cmd_topic_reject,
    'topic-create': cmd_topic_create,
    'topic-update': cmd_topic_update,
    'topic-deprecate': cmd_topic_deprecate,
    'library-list': cmd_library_list,
    'library-register': cmd_library_register,
    'library-open': cmd_library_open,
    'backup-create': cmd_backup_create,
    'backup-list': cmd_backup_list,
    'backup-restore': cmd_backup_restore,
}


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
    p.add_argument('--action', required=True, choices=list(ACTIONS) + ['reopen'])
    p.add_argument('--targets', default=None)
    p.add_argument('--reason', default=None)

    p = sub.add_parser('approve-edited')
    p.add_argument('--note', required=True)
    p.add_argument('--proposal', required=True)

    p = sub.add_parser('revoke')
    p.add_argument('--note', required=True)
    p.add_argument('--reason', required=True)

    p = sub.add_parser('resolve')
    p.add_argument('--journal', required=True)
    p.add_argument('--choice', required=True, choices=['original', 'intended', 'current'])
    p.add_argument('--expected-sha', default=None)

    p = sub.add_parser('search')
    p.add_argument('--query', default='')
    p.add_argument('--type', default=None)
    p.add_argument('--domain', default=None)
    p.add_argument('--topic', default=None)

    sub.add_parser('stats')
    sub.add_parser('engine')
    sub.add_parser('save-model-config')
    sub.add_parser('test-model')

    sub.add_parser('create-note')
    sub.add_parser('note-detail').add_argument('--note', required=True)
    sub.add_parser('update-note').add_argument('--note', required=True)
    sub.add_parser('rename-note').add_argument('--note', required=True)

    p = sub.add_parser('link-add')
    p.add_argument('--note', required=True)
    p.add_argument('--target', required=True)
    p.add_argument('--relation', default='related')
    p.add_argument('--reason', default='手动关联')

    p = sub.add_parser('link-remove')
    p.add_argument('--note', required=True)
    p.add_argument('--target', required=True)

    sub.add_parser('archive-note').add_argument('--note', required=True)
    sub.add_parser('unarchive-note').add_argument('--note', required=True)
    sub.add_parser('list-archived')

    sub.add_parser('domains')
    p = sub.add_parser('topics')
    p.add_argument('--domain', default=None)
    p.add_argument('--facet', default=None)
    p.add_argument('--query', default=None)
    p.add_argument('--origin', default=None)
    p.add_argument('--include-deprecated', action='store_true')

    sub.add_parser('topic-detail').add_argument('--topic', required=True)
    sub.add_parser('topic-suggest')
    p = sub.add_parser('topic-approve')
    p.add_argument('--proposal', required=True)
    p.add_argument('--with-overrides', action='store_true')
    p = sub.add_parser('topic-reject')
    p.add_argument('--proposal', required=True)
    p.add_argument('--reason', default='')
    sub.add_parser('topic-create')
    sub.add_parser('topic-update').add_argument('--topic', required=True)
    p = sub.add_parser('topic-deprecate')
    p.add_argument('--topic', required=True)
    p.add_argument('--replaced-by', default='')

    p = sub.add_parser('library-list')
    p.add_argument('--material-type', default=None)
    p.add_argument('--reading-status', default=None)
    p.add_argument('--query', default=None)
    sub.add_parser('library-register')
    sub.add_parser('library-open').add_argument('--note', required=True)

    p = sub.add_parser('backup-create')
    p.add_argument('--output-dir', default=None)
    p = sub.add_parser('backup-list')
    p.add_argument('--backup-dir', default=None)
    p = sub.add_parser('backup-restore')
    p.add_argument('--archive', required=True)
    p.add_argument('--target', required=True)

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
