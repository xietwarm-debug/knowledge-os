"""World Knowledge Map (L1-L3) taxonomy query, staging, approval, and management.

Implements R01 three-tier faceted architecture:
  L1: 12 stable domains (D01-D12)
  L2: 5 orthogonal facets (discipline / technology / industry / concept / issue)
      clearly distinguishing world_nav (foundation vocabulary) vs personal topics
  L3: Notes, sources, questions, and research records linked via stable topic IDs.

Internal IDs (Dxx, T-xxxx) remain stable in Markdown YAML and JSON, while the
UI always presents Chinese labels first.
"""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from services.vault_core import (VaultError, atomic_write, now, read_note_bytes,
                                 safe_title)

FACET_META = {
    'discipline': {'id': 'discipline', 'label': '学科', 'order': 1},
    'technology': {'id': 'technology', 'label': '技术', 'order': 2},
    'industry': {'id': 'industry', 'label': '产业', 'order': 3},
    'concept': {'id': 'concept', 'label': '概念与方法', 'order': 4},
    'issue': {'id': 'issue', 'label': '现实议题', 'order': 5},
}

TYPE_LABELS = {
    'idea': '灵感',
    'question': '问题',
    'concept': '概念',
    'source': '资料',
    'research': '研究',
}


def _norm(text: str) -> str:
    return re.sub(r'\s+', '', str(text or '')).casefold()


def _load_registry(vault):
    path = vault.path('System/taxonomy.json')
    reg = json.loads(vault.safe_read(path))
    reg.setdefault('staging_topics', [])
    reg.setdefault('facets', list(FACET_META.values()))
    return reg, path


def _save_registry(vault, reg, path):
    atomic_write(path, (json.dumps(reg, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    vault.registry = reg


def _clean_str_list(values, limit=20):
    out, seen = [], set()
    for item in values or []:
        s = str(item or '').strip()
        if not s:
            continue
        key = _norm(s)
        if key not in seen:
            seen.add(key)
            out.append(s)
        if len(out) >= limit:
            break
    return out


def _notes_index(vault):
    """Collect active vault notes with resolved titles, types, domains, topics."""
    notes = []
    for note_id, path in vault._index_by_id().items():
        try:
            note = read_note_bytes(vault.read_bytes(path), path)
        except VaultError:
            continue
        meta = note['meta']
        notes.append({
            'note_id': note_id,
            'path': path.relative_to(vault.root).as_posix(),
            'title': safe_title(note),
            'type': meta.get('type', 'idea'),
            'type_label': TYPE_LABELS.get(meta.get('type', 'idea'), '笔记'),
            'domains': list(meta.get('domains') or []),
            'topics': list(meta.get('topics') or []),
            'ai_status': meta.get('ai_status', 'pending'),
            'understanding': meta.get('understanding', 'not_assessed'),
            'verification': meta.get('verification', 'unverified'),
            'created': meta.get('created', ''),
            'excerpt': note['body'].decode('utf-8', errors='replace').strip()[:160],
        })
    return notes


def _resolved_topic_ids(reg):
    """Build forwarding map so deprecated topics still surface under replacement."""
    active = {t['id']: t for t in reg['approved_topics']}
    reverse = {}
    for t in reg['approved_topics']:
        if t.get('status') == 'deprecated':
            for target in t.get('replaced_by') or []:
                reverse.setdefault(target, set()).add(t['id'])
    return active, reverse


def list_domains(vault):
    reg, _ = _load_registry(vault)
    notes = _notes_index(vault)
    topics = [t for t in reg['approved_topics'] if t.get('status', 'active') != 'deprecated']

    result = []
    for dom in reg['domains']:
        did = dom['id']
        dom_notes = [n for n in notes if did in n['domains']]
        dom_topics = [t for t in topics if did in (t.get('domains') or [])]
        topic_counts = {}
        for n in notes:
            for tid in n['topics']:
                topic_counts[tid] = topic_counts.get(tid, 0) + 1
        personal_topics = [t for t in dom_topics if t.get('origin') == 'personal' or topic_counts.get(t['id'], 0) > 0]
        facet_counts = {fid: sum(1 for t in dom_topics if t.get('facet_kind') == fid) for fid in FACET_META}
        result.append({
            'id': did,
            'label': dom['label'],
            'macro_group': dom.get('macro_group', ''),
            'includes': dom.get('includes', ''),
            'excludes': dom.get('excludes', ''),
            'note_count': len(dom_notes),
            'topic_count': len(dom_topics),
            'personal_topic_count': len(personal_topics),
            'world_nav_topic_count': sum(1 for t in dom_topics if t.get('origin', 'world_nav') == 'world_nav'),
            'facet_counts': facet_counts,
        })
    return {'ok': True, 'domains': result, 'facets': list(FACET_META.values()),
            'staging_count': sum(1 for s in reg.get('staging_topics') or [] if s.get('status') == 'pending')}


def list_topics(vault, *, domain=None, facet=None, query=None, origin=None, include_deprecated=False):
    reg, _ = _load_registry(vault)
    notes = _notes_index(vault)
    domain_map = {d['id']: d['label'] for d in reg['domains']}
    topic_map, reverse_dep = _resolved_topic_ids(reg)

    # Count notes per topic (including deprecated aliases)
    notes_by_topic = {}
    for n in notes:
        for tid in n['topics']:
            notes_by_topic.setdefault(tid, []).append(n)

    # Compute narrower links from broader pointers
    narrower_map = {}
    for t in reg['approved_topics']:
        if t.get('status', 'active') == 'deprecated':
            continue
        for b in t.get('broader') or []:
            narrower_map.setdefault(b, []).append(t['id'])

    needle = _norm(query) if query else ''
    items = []
    for t in reg['approved_topics']:
        status = t.get('status', 'active')
        if not include_deprecated and status == 'deprecated':
            continue
        t_domains = list(t.get('domains') or [])
        if domain and domain not in t_domains:
            continue
        if facet and t.get('facet_kind') != facet:
            continue

        direct_notes = list(notes_by_topic.get(t['id'], []))
        seen_nids = {n['note_id'] for n in direct_notes}
        for old_id in reverse_dep.get(t['id'], ()):
            for n in notes_by_topic.get(old_id, []):
                if n['note_id'] not in seen_nids:
                    direct_notes.append(n)
                    seen_nids.add(n['note_id'])

        t_origin = t.get('origin', 'world_nav')
        is_accumulated = (t_origin == 'personal') or (len(direct_notes) > 0)
        if origin == 'personal' and not is_accumulated:
            continue
        if origin == 'world_nav' and t_origin != 'world_nav':
            continue

        if needle:
            hay = _norm(' '.join([t['label'], *(t.get('aliases') or []), t.get('scope_note', ''),
                                  *(domain_map.get(d, '') for d in t_domains)]))
            if needle not in hay:
                continue

        facet_info = FACET_META.get(t.get('facet_kind'), {'id': t.get('facet_kind', 'concept'), 'label': '概念与方法'})
        items.append({
            'id': t['id'],
            'label': t['label'],
            'facet_kind': facet_info['id'],
            'facet_label': facet_info['label'],
            'domains': [{'id': d, 'label': domain_map.get(d, d)} for d in t_domains],
            'aliases': list(t.get('aliases') or []),
            'scope_note': t.get('scope_note', ''),
            'broader': [{'id': b, 'label': topic_map[b]['label']} for b in (t.get('broader') or []) if b in topic_map],
            'narrower': [{'id': n, 'label': topic_map[n]['label']} for n in narrower_map.get(t['id'], []) if n in topic_map],
            'related': [{'id': r, 'label': topic_map[r]['label']} for r in (t.get('related') or []) if r in topic_map],
            'origin': t_origin,
            'is_accumulated': is_accumulated,
            'status': status,
            'replaced_by': list(t.get('replaced_by') or []),
            'note_count': len(direct_notes),
        })

    items.sort(key=lambda x: (not x['is_accumulated'], -x['note_count'],
                              FACET_META.get(x['facet_kind'], {}).get('order', 9), x['label']))
    staging = [s for s in (reg.get('staging_topics') or []) if s.get('status', 'pending') == 'pending']
    return {'ok': True, 'count': len(items), 'topics': items, 'staging': staging,
            'facets': list(FACET_META.values())}


def topic_detail(vault, topic_id):
    reg, _ = _load_registry(vault)
    domain_map = {d['id']: d['label'] for d in reg['domains']}
    topic_map, reverse_dep = _resolved_topic_ids(reg)
    topic = topic_map.get(topic_id)
    if not topic:
        raise VaultError('未找到该主题。')
    notes = _notes_index(vault)
    match_ids = {topic_id} | set(reverse_dep.get(topic_id, ()))
    linked = [n for n in notes if any(tid in match_ids for tid in n['topics'])]
    linked.sort(key=lambda n: n.get('created', ''), reverse=True)

    narrower = [{'id': t['id'], 'label': t['label'], 'facet_label': FACET_META.get(t.get('facet_kind'), {}).get('label', '')}
                for t in reg['approved_topics']
                if t.get('status', 'active') != 'deprecated' and topic_id in (t.get('broader') or [])]

    grouped = {
        'notes': [n for n in linked if n['type'] in ('concept', 'idea')],
        'sources': [n for n in linked if n['type'] == 'source'],
        'questions': [n for n in linked if n['type'] == 'question'],
        'research': [n for n in linked if n['type'] == 'research'],
    }
    facet_info = FACET_META.get(topic.get('facet_kind'), {'id': 'concept', 'label': '概念与方法'})
    return {
        'ok': True,
        'topic': {
            'id': topic['id'],
            'label': topic['label'],
            'facet_kind': facet_info['id'],
            'facet_label': facet_info['label'],
            'domains': [{'id': d, 'label': domain_map.get(d, d)} for d in (topic.get('domains') or [])],
            'aliases': list(topic.get('aliases') or []),
            'triggers': list(topic.get('triggers') or []),
            'negative': list(topic.get('negative') or []),
            'scope_note': topic.get('scope_note', ''),
            'origin': topic.get('origin', 'world_nav'),
            'is_accumulated': (topic.get('origin') == 'personal') or bool(linked),
            'status': topic.get('status', 'active'),
            'replaced_by': [{'id': r, 'label': topic_map[r]['label']} for r in (topic.get('replaced_by') or []) if r in topic_map],
            'broader': [{'id': b, 'label': topic_map[b]['label']} for b in (topic.get('broader') or []) if b in topic_map],
            'narrower': narrower,
            'related': [{'id': r, 'label': topic_map[r]['label']} for r in (topic.get('related') or []) if r in topic_map],
        },
        'notes': linked,
        'grouped': grouped,
        'counts': {k: len(v) for k, v in grouped.items()} | {'total': len(linked)},
    }


def _next_topic_id(reg):
    max_num = 0
    for t in reg['approved_topics']:
        m = re.fullmatch(r'T-(\d+)', str(t.get('id', '')))
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f'T-{max_num + 1:04d}'


def _validate_topic_fields(reg, label, facet_kind, domains, broader=(), related=(), *, exclude_id=None):
    label = str(label or '').strip()
    if not label or len(label) > 40:
        raise VaultError('主题名称须为 1 到 40 个字符。')
    if facet_kind not in FACET_META:
        raise VaultError('主题分面必须属于五维分面之一。')
    valid_domains = {d['id'] for d in reg['domains']}
    domains = list(dict.fromkeys(domains or []))
    if not 1 <= len(domains) <= 3 or not set(domains) <= valid_domains:
        raise VaultError('主题必须归属 1 到 3 个有效领域。')

    # Duplicate check against existing labels & aliases (Gate 1)
    norm_label = _norm(label)
    for t in reg['approved_topics']:
        if t['id'] == exclude_id or t.get('status') == 'deprecated':
            continue
        names = [t['label'], *(t.get('aliases') or [])]
        if any(_norm(n) == norm_label for n in names):
            raise VaultError(f'主题「{label}」已存在或与现有同义词重复（{t["label"]}）。')

    topic_map = {t['id']: t for t in reg['approved_topics'] if t.get('status', 'active') != 'deprecated'}
    broader = [b for b in dict.fromkeys(broader or []) if b != exclude_id]
    related = [r for r in dict.fromkeys(related or []) if r != exclude_id]
    if not set(broader) <= set(topic_map):
        raise VaultError('上位主题不存在。')
    if not set(related) <= set(topic_map):
        raise VaultError('相关主题不存在。')
    # Enforce max 1-level hierarchy depth (R01 §6.1)
    for b in broader:
        if topic_map[b].get('broader'):
            raise VaultError(f'上位主题「{topic_map[b]["label"]}」已有上位节点，最多支持两层主题关系。')
    if exclude_id and broader:
        has_children = any(exclude_id in (t.get('broader') or []) for t in topic_map.values())
        if has_children:
            raise VaultError('该主题已有下位主题，不能再挂到其他上位主题下。')
    return label, facet_kind, domains, broader, related


def suggest_topic(vault, *, label, facet_kind, domains, aliases=(), scope_note='',
                  broader=(), related=(), reason='', source_note_id=None):
    with vault.locked():
        reg, path = _load_registry(vault)
        label, facet_kind, domains, broader, related = _validate_topic_fields(
            reg, label, facet_kind, domains, broader, related)
        staging = reg.setdefault('staging_topics', [])
        norm_label = _norm(label)
        for existing in staging:
            if existing.get('status') == 'pending' and _norm(existing.get('label')) == norm_label:
                if source_note_id and source_note_id not in existing.setdefault('supporting_notes', []):
                    existing['supporting_notes'].append(source_note_id)
                existing['updated_at'] = now()
                _save_registry(vault, reg, path)
                return {'ok': True, 'proposal': existing, 'deduplicated': True}
        proposal = {
            'proposal_id': str(uuid.uuid4()),
            'label': label,
            'facet_kind': facet_kind,
            'domains': domains,
            'aliases': _clean_str_list(aliases),
            'scope_note': str(scope_note or '').strip()[:200],
            'broader': broader,
            'related': related,
            'reason': str(reason or '').strip()[:200],
            'supporting_notes': [source_note_id] if source_note_id else [],
            'status': 'pending',
            'created_at': now(),
        }
        staging.append(proposal)
        _save_registry(vault, reg, path)
        return {'ok': True, 'proposal': proposal, 'deduplicated': False}


def approve_staged_topic(vault, proposal_id, overrides=None):
    overrides = overrides or {}
    with vault.locked():
        reg, path = _load_registry(vault)
        staging = reg.setdefault('staging_topics', [])
        entry = next((s for s in staging if s.get('proposal_id') == proposal_id and s.get('status') == 'pending'), None)
        if not entry:
            raise VaultError('未找到待批准的主题建议。')
        label = overrides.get('label', entry['label'])
        facet_kind = overrides.get('facet_kind', entry['facet_kind'])
        domains = overrides.get('domains', entry['domains'])
        broader = overrides.get('broader', entry.get('broader', []))
        related = overrides.get('related', entry.get('related', []))
        aliases = _clean_str_list(overrides.get('aliases', entry.get('aliases', [])))
        scope_note = str(overrides.get('scope_note', entry.get('scope_note', ''))).strip()[:200]
        label, facet_kind, domains, broader, related = _validate_topic_fields(
            reg, label, facet_kind, domains, broader, related)
        tid = _next_topic_id(reg)
        new_topic = {
            'id': tid,
            'label': label,
            'facet_kind': facet_kind,
            'aliases': aliases,
            'triggers': [],
            'negative': [],
            'domains': domains,
            'broader': broader,
            'related': related,
            'scope_note': scope_note,
            'origin': 'personal',
            'status': 'active',
            'replaced_by': [],
        }
        reg['approved_topics'].append(new_topic)
        entry['status'] = 'approved'
        entry['approved_topic_id'] = tid
        entry['approved_at'] = now()
        _save_registry(vault, reg, path)
        return {'ok': True, 'topic': new_topic, 'proposal_id': proposal_id}


def reject_staged_topic(vault, proposal_id, reason=''):
    with vault.locked():
        reg, path = _load_registry(vault)
        entry = next((s for s in reg.get('staging_topics', [])
                      if s.get('proposal_id') == proposal_id and s.get('status') == 'pending'), None)
        if not entry:
            raise VaultError('未找到待处理的主题建议。')
        entry['status'] = 'rejected'
        entry['reject_reason'] = str(reason or '').strip()[:160]
        entry['rejected_at'] = now()
        _save_registry(vault, reg, path)
        return {'ok': True, 'proposal_id': proposal_id, 'status': 'rejected'}


def create_topic(vault, *, label, facet_kind, domains, aliases=(), triggers=(), negative=(),
                 scope_note='', broader=(), related=(), origin='personal'):
    with vault.locked():
        reg, path = _load_registry(vault)
        label, facet_kind, domains, broader, related = _validate_topic_fields(
            reg, label, facet_kind, domains, broader, related)
        tid = _next_topic_id(reg)
        new_topic = {
            'id': tid,
            'label': label,
            'facet_kind': facet_kind,
            'aliases': _clean_str_list(aliases),
            'triggers': _clean_str_list(triggers),
            'negative': _clean_str_list(negative),
            'domains': domains,
            'broader': broader,
            'related': related,
            'scope_note': str(scope_note or '').strip()[:200],
            'origin': 'personal' if origin != 'world_nav' else 'world_nav',
            'status': 'active',
            'replaced_by': [],
        }
        reg['approved_topics'].append(new_topic)
        _save_registry(vault, reg, path)
        return {'ok': True, 'topic': new_topic}


def update_topic(vault, topic_id, changes):
    with vault.locked():
        reg, path = _load_registry(vault)
        topic = next((t for t in reg['approved_topics'] if t['id'] == topic_id), None)
        if not topic:
            raise VaultError('未找到要修改的主题。')
        old_label = topic['label']
        label = changes.get('label', topic['label'])
        facet_kind = changes.get('facet_kind', topic['facet_kind'])
        domains = changes.get('domains', topic['domains'])
        broader = changes.get('broader', topic.get('broader', []))
        related = changes.get('related', topic.get('related', []))
        label, facet_kind, domains, broader, related = _validate_topic_fields(
            reg, label, facet_kind, domains, broader, related, exclude_id=topic_id)
        aliases = _clean_str_list(changes.get('aliases', topic.get('aliases', [])))
        if _norm(label) != _norm(old_label) and _norm(old_label) not in {_norm(a) for a in aliases}:
            aliases.append(old_label)
        topic['label'] = label
        topic['facet_kind'] = facet_kind
        topic['domains'] = domains
        topic['aliases'] = aliases
        if 'triggers' in changes:
            topic['triggers'] = _clean_str_list(changes['triggers'])
        if 'negative' in changes:
            topic['negative'] = _clean_str_list(changes['negative'])
        if 'scope_note' in changes:
            topic['scope_note'] = str(changes['scope_note'] or '').strip()[:200]
        topic['broader'] = broader
        topic['related'] = related
        if 'origin' in changes and changes['origin'] in ('personal', 'world_nav'):
            topic['origin'] = changes['origin']
        _save_registry(vault, reg, path)
        return {'ok': True, 'topic': topic}


def deprecate_topic(vault, topic_id, replaced_by=()):
    with vault.locked():
        reg, path = _load_registry(vault)
        topic = next((t for t in reg['approved_topics'] if t['id'] == topic_id), None)
        if not topic:
            raise VaultError('未找到该主题。')
        active_ids = {t['id'] for t in reg['approved_topics'] if t['id'] != topic_id and t.get('status', 'active') != 'deprecated'}
        targets = [r for r in dict.fromkeys(replaced_by or []) if r in active_ids]
        topic['status'] = 'deprecated'
        topic['replaced_by'] = targets
        _save_registry(vault, reg, path)
        return {'ok': True, 'topic': topic}
