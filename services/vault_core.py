"""A conservative Markdown/YAML proposal and human-approval pipeline.

Only a caller-selected, experiment-named vault is written. Original body bytes,
privacy and candidate revisions are checked before every publish.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import uuid
import msvcrt
from contextlib import contextmanager
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FIELDS = {'id', 'schema_version', 'created', 'type', 'domains', 'topics', 'source_kind',
                 'verification', 'understanding', 'ai_status', 'privacy'}
OPTIONAL_FIELDS = {'statement_kind', 'source_ref', 'aliases', 'review_ref', 'related'}
TYPES = {'idea', 'question', 'concept', 'source', 'research'}
STATEMENTS = {'unspecified', 'question', 'opinion', 'hypothesis', 'factual_claim'}
RELATIONS = {'related', 'example_of', 'extends', 'contrasts_with'}
APPROVAL_FIELDS = {'type', 'statement_kind', 'domains', 'topics', 'related', 'review_ref', 'ai_status'}


class VaultError(ValueError):
    """Refusal with no private content embedded."""


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_hash(obj):
    return sha(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8'))


def scalar(value):
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, list):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def split_document(data):
    if not data.startswith(b'---\n') and not data.startswith(b'---\r\n'):
        raise VaultError('Expected UTF-8 Markdown frontmatter.')
    newline = b'\r\n' if data.startswith(b'---\r\n') else b'\n'
    match = re.search(br'(?:\r?\n)---[ \t]*(?:\r?\n)', data)
    if not match:
        raise VaultError('Unclosed frontmatter.')
    end = match.start()
    body_start = match.end()
    return data[:end].decode('utf-8'), data[body_start:], newline


def parse_meta(frontmatter):
    meta = {}
    for line in frontmatter.splitlines()[1:]:
        key, sep, value = line.partition(': ')
        if not sep or key in meta or not re.fullmatch(r'[a-z_]+', key):
            raise VaultError('Duplicate or unsupported frontmatter line.')
        try:
            meta[key] = json.loads(value)
        except ValueError:
            raise VaultError('Only the authored JSON-compatible YAML subset is accepted.') from None
    return meta


def read_note_bytes(data, path):
    front, body, newline = split_document(data)
    return {'path': path, 'bytes': data, 'meta': parse_meta(front), 'body': body, 'newline': newline}


def read_note(path):
    data = path.read_bytes()
    front, body, newline = split_document(data)
    meta = parse_meta(front)
    return {'path': path, 'bytes': data, 'meta': meta, 'body': body, 'newline': newline}


def unique_list(value, field):
    if (not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value)
            or len(value) != len(set(value))):
        raise VaultError(f'Invalid {field}.')


def check_uuid(value):
    try:
        parsed = uuid.UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise VaultError('Invalid UUIDv4.') from None
    if parsed.version != 4 or str(parsed) != value:
        raise VaultError('Invalid UUIDv4.')


def validate_note(note, registry):
    meta = note['meta']
    if not SCHEMA_FIELDS <= set(meta) <= SCHEMA_FIELDS | OPTIONAL_FIELDS:
        raise VaultError('Unknown or missing note fields.')
    check_uuid(meta['id'])
    if type(meta['schema_version']) is not int or meta['schema_version'] != 1:
        raise VaultError('Unsupported schema version.')
    try:
        datetime.strptime(meta['created'], '%Y-%m-%dT%H:%M:%SZ')
    except (ValueError, TypeError):
        raise VaultError('Invalid UTC timestamp.') from None
    enums = {'type': TYPES, 'source_kind': {'personal', 'external', 'mixed', 'synthetic'},
             'verification': {'unverified', 'supported', 'disputed'},
             'understanding': {'not_assessed', 'can_explain', 'can_apply'},
             'ai_status': {'pending', 'review', 'approved', 'deferred', 'conflict'},
             'privacy': {'private', 'public', 'synthetic'}}
    for key, allowed in enums.items():
        if meta[key] not in allowed or not isinstance(meta[key], str):
            raise VaultError(f'Invalid {key}.')
    for key in ('domains', 'topics', 'aliases', 'related'):
        unique_list(meta.get(key, []), key)
    domains = {x['id'] for x in registry['domains']}
    topics = {x['id'] for x in registry['approved_topics']}
    if len(meta['domains']) > 3 or not set(meta['domains']) <= domains:
        raise VaultError('Invalid domains.')
    if len(meta['topics']) > 5 or not set(meta['topics']) <= topics:
        raise VaultError('Unapproved topics.')
    if meta.get('statement_kind', 'unspecified') not in STATEMENTS:
        raise VaultError('Invalid statement kind.')
    if 'review_ref' in meta:
        check_uuid(meta['review_ref'])
    for link in meta.get('related', []):
        if not re.fullmatch(r'\[\[[0-9a-f-]{36}(?:\|[^\]\r\n]+)?\]\]', link):
            raise VaultError('Invalid published link.')


def write_document(note, meta):
    lines = ['---'] + [f'{key}: {scalar(meta[key])}' for key in meta] + ['---']
    new_front = note['newline'].decode().join(lines).encode('utf-8')
    return new_front + note['newline'] + note['body']


def atomic_write(path, data, expected=None):
    if expected is not None and path.read_bytes() != expected:
        raise VaultError('File changed during approval; nothing written.')
    temp = path.with_name('.' + path.name + f'.{uuid.uuid4().hex}.kos-tmp')
    try:
        with temp.open('xb') as handle:
            handle.write(data)
            handle.flush()
        if expected is not None and path.read_bytes() != expected:
            raise VaultError('File changed during approval; nothing written.')
        temp.replace(path)
    finally:
        if temp.exists():
            temp.unlink()


def safe_title(note):
    lines = note['body'].decode('utf-8').splitlines()
    title = next((line.lstrip('# ').strip() for line in lines if line.strip()), note['meta']['id'])
    return title.replace('[', '（').replace(']', '）').replace('|', '／').replace('\r', ' ').replace('\n', ' ')[:80]


class Vault:
    def __init__(self, path):
        self.root = Path(path).resolve()
        if self.root.name != 'Knowledge-OS-Lab' or not self.root.is_dir():
            raise VaultError('Only an existing directory named Knowledge-OS-Lab is permitted.')
        if self.root.is_symlink() or (self.root / '.obsidian').is_symlink():
            raise VaultError('Vault and configuration must not be symlinks.')
        self.registry = json.loads((self.root / 'System' / 'taxonomy.json').read_text(encoding='utf-8'))
        path = self.path('System/lab.lock')
        path.touch(exist_ok=True)

    def approve(self, note_id, accepted=None, reject_reason=None, proposal_id=None):
        with self.locked():
            return self._approve(note_id, accepted, reject_reason, proposal_id)

    def recover(self):
        with self.locked():
            return self._recover()

    @contextmanager
    def locked(self):
        path = self.path('System/lab.lock')
        with path.open('a+b') as handle:
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

    def path(self, relative):
        if Path(relative).is_absolute() or '..' in Path(relative).parts:
            raise VaultError('Unsafe relative vault path.')
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise VaultError('Unsafe relative vault path.')
        return path

    def find(self, note_id):
        check_uuid(note_id)
        path = None
        for directory in ('Inbox', 'Notes', 'Sources'):
            candidate = self.path(f'{directory}/{note_id}.md')
            if candidate.exists():
                if path is not None:
                    raise VaultError('Duplicate note path for ID.')
                path = candidate
        if path is None:
            raise VaultError('Note not found.')
        note = read_note(path)
        validate_note(note, self.registry)
        if note['meta']['id'] != note_id:
            raise VaultError('Note ID mismatch.')
        return note

    def candidates(self, exclude_id=None):
        result = {}
        for directory in ('Notes', 'Sources'):
            folder = self.path(directory)
            if not folder.exists():
                continue
            for path in folder.glob('*.md'):
                note = read_note(path)
                validate_note(note, self.registry)
                note_id = note['meta']['id']
                if note_id == exclude_id:
                    continue
                if note_id in result:
                    raise VaultError('Duplicate note ID.')
                result[note_id] = note
        return result

    def capture(self, raw, privacy='private'):
        if privacy not in ('private', 'synthetic') or not isinstance(raw, str) or not raw.strip():
            raise VaultError('Capture requires nonempty text and private/synthetic privacy.')
        if len(raw.encode('utf-8')) > 65536:
            raise VaultError('Capture exceeds 64 KiB.')
        note_id = str(uuid.uuid4())
        meta = {'id': note_id, 'schema_version': 1, 'created': now(), 'type': 'idea', 'domains': [],
                'topics': [], 'source_kind': 'synthetic' if privacy == 'synthetic' else 'personal',
                'verification': 'unverified', 'understanding': 'not_assessed', 'ai_status': 'pending', 'privacy': privacy}
        body = raw.encode('utf-8')
        path = self.path(f'Inbox/{note_id}.md')
        path.parent.mkdir(exist_ok=True)
        with path.open('xb') as handle:
            handle.write(write_document({'newline': b'\n', 'body': body}, meta))
        return note_id

    def recall(self, raw, exclude_id):
        candidates = self.candidates(exclude_id)
        scores = {}
        for topic in self.registry['approved_topics']:
            matched = [term for term in [topic['label'], *topic['aliases'], *topic['triggers']] if term.lower() in raw.lower()]
            if not matched or any(cue in raw for cue in topic['negative']):
                continue
            for note_id, note in candidates.items():
                meta = note['meta']
                if topic['id'] in meta.get('topics', []) or any(term.lower() in (note['body'].decode('utf-8') + str(meta.get('aliases', []))).lower() for term in [topic['label'], *topic['aliases']]):
                    scores[note_id] = max(scores.get(note_id, 0), sum(len(x) for x in matched))
        return [note_id for note_id, _ in sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))[:5]]

    def propose(self, note_id, remote=None):
        with self.locked():
            return self._propose(note_id, remote)

    def _propose(self, note_id, remote=None):
        note = self.find(note_id)
        if note['meta'].get('review_ref'):
            return {'proposal_id': None, 'note_id': note_id, 'status': 'already_published',
                    'review_ref': note['meta']['review_ref'],
                    'response': {'suggested_title': safe_title(note), 'type': note['meta']['type'],
                                 'statement_kind': note['meta'].get('statement_kind', 'unspecified'),
                                 'domain_ids': note['meta']['domains'], 'approved_topic_ids': note['meta']['topics'],
                                 'topic_suggestions': [], 'verification': note['meta']['verification'],
                                 'links': [{'target_id': link.split('|')[0].strip('[]'), 'relation': 'related',
                                            'reason': '已发布的关系，见回执。'} for link in note['meta'].get('related', [])]},
                    'note': '该记录已发布，不生成新提议。'}
        raw = note['body'].decode('utf-8')
        candidates = self.candidates(note_id)
        recalled = self.recall(raw, note_id)
        allowed = {target: sha(candidates[target]['bytes']) for target in recalled}
        topics = sorted({topic['id'] for topic in self.registry['approved_topics']
                         if any(term.lower() in raw.lower() for term in [topic['label'], *topic['aliases'], *topic['triggers']])
                         and not any(cue in raw for cue in topic['negative'])})
        topic_domains = [d for topic in self.registry['approved_topics'] if topic['id'] in topics for d in topic['domains']]
        domains = sorted(set(topic_domains))[:3]
        kind = 'question' if any(c in raw for c in ('？', '?', '为什么', '如何', '是否', '能否')) else 'idea'
        statement = 'question' if kind == 'question' else ('opinion' if any(c in raw for c in ('我觉得', '我认为')) else 'unspecified')
        title = raw.strip().splitlines()[0][:80]
        response = {'suggested_title': title, 'type': kind, 'statement_kind': statement, 'domain_ids': domains,
                    'approved_topic_ids': topics, 'topic_suggestions': [], 'verification': 'unverified',
                    'links': [{'target_id': target, 'relation': 'related', 'reason': '命中受控主题或概念别名，请核对实际语境。'} for target in recalled]}
        validate_response(response, allowed, self.registry)
        model_id = 'local-controlled-rules-v1'
        remote_status = 'not_requested'
        if remote is not None:
            # Remote is a second stage: it can only narrow what local rules found.
            from services.remote_gate import RemoteGate, ask_remote, merge_remote
            client, model = remote
            payload, sent_ids = RemoteGate(self).build(note, candidates, recalled)
            try:
                answer = ask_remote(client, model, payload)
            except Exception as exc:  # gateway errors are safe strings; keep local proposal
                remote_status = 'failed'
                proposal = self._write_proposal(note_id, note, allowed, response, model_id, remote_status, str(exc)[:200])
                return proposal
            try:
                response = merge_remote({'response': response}, answer['answer'], allowed, self.registry)
                model_id = model
                remote_status = 'applied'
            except VaultError as exc:
                remote_status = 'rejected_by_contract'
                response = self._local_response(raw, kind, statement, title, domains, topics, recalled)
                model_id = 'local-controlled-rules-v1'
        proposal = self._write_proposal(note_id, note, allowed, response, model_id, remote_status)
        return proposal

    @staticmethod
    def _local_response(raw, kind, statement, title, domains, topics, recalled):
        return {'suggested_title': title, 'type': kind, 'statement_kind': statement, 'domain_ids': domains,
                'approved_topic_ids': topics, 'topic_suggestions': [], 'verification': 'unverified',
                'links': [{'target_id': target, 'relation': 'related', 'reason': '命中受控主题或概念别名，请核对实际语境。'} for target in recalled]}

    def _write_proposal(self, note_id, note, allowed, response, model_id, remote_status, error=None):
        validate_response(response, allowed, self.registry)
        proposal = {'envelope_version': 1, 'proposal_id': str(uuid.uuid4()), 'note_id': note_id,
                    'input_hash': sha(note['body']), 'source_revision': sha(note['bytes']),
                    'vocab_version': self.registry['vocab_version'], 'privacy': note['meta']['privacy'], 'model_id': model_id,
                    'generated_at': now(), 'candidate_revisions': allowed, 'response': response, 'status': 'pending',
                    'remote_status': remote_status}
        if error:
            proposal['remote_error'] = error
        target = self.path(f'Reviews/{note_id}.json')
        target.parent.mkdir(exist_ok=True)
        if target.exists():
            previous = json.loads(target.read_text(encoding='utf-8'))
            if previous.get('status') == 'consumed' and self.find(note_id)['meta'].get('review_ref'):
                raise VaultError('Proposal was already consumed; the note is published.')
            if (previous.get('source_revision') == proposal['source_revision'] and previous.get('candidate_revisions') == allowed
                    and previous.get('model_id') == model_id):
                proposal['proposal_id'] = previous['proposal_id']
                proposal['generated_at'] = previous['generated_at']
        target.write_text(json.dumps(proposal, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        self.path(f'Reviews/{note_id}.md').write_text(self.review_markdown(note_id), encoding='utf-8')
        return proposal

    def defer(self, note_id, proposal_id):
        """W05 '稍后': keep the proposal, change nothing on the note."""
        with self.locked():
            path = self.path(f'Reviews/{note_id}.json')
            proposal = json.loads(path.read_text(encoding='utf-8'))
            if proposal.get('status') != 'pending' or proposal.get('proposal_id') != proposal_id:
                raise VaultError('Only the current pending proposal can be deferred.')
            proposal['status'] = 'deferred'
            atomic_write(path, (json.dumps(proposal, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
            self.path(f'Reviews/{note_id}.md').write_text(self.review_markdown(note_id), encoding='utf-8')
            return {'status': 'deferred', 'proposal_id': proposal_id}

    def reopen(self, note_id):
        """Re-activate a deferred proposal after it has been re-read."""
        with self.locked():
            path = self.path(f'Reviews/{note_id}.json')
            proposal = json.loads(path.read_text(encoding='utf-8'))
            if proposal.get('status') != 'deferred':
                raise VaultError('Only a deferred proposal can be reopened.')
            note = self.find(note_id)
            if proposal.get('source_revision') != sha(note['bytes']) or proposal.get('privacy') != note['meta']['privacy']:
                raise VaultError('The note changed while deferred; generate a new proposal.')
            proposal['status'] = 'pending'
            proposal['proposal_id'] = str(uuid.uuid4())
            proposal['generated_at'] = now()
            atomic_write(path, (json.dumps(proposal, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
            self.path(f'Reviews/{note_id}.md').write_text(self.review_markdown(note_id), encoding='utf-8')
            return {'status': 'pending', 'proposal_id': proposal['proposal_id']}

    def revoke(self, note_id, reason):
        """W05 '撤销': append a new receipt that restores the pre-approval state."""
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 160:
            raise VaultError('Revocation requires a reason of 1-160 characters.')
        with self.locked():
            note = self.find(note_id)
            original_id = note['meta'].get('review_ref')
            if not original_id:
                raise VaultError('Nothing to revoke: the note has no applied receipt.')
            original_path = self.path(f'Receipts/{original_id}.json')
            original = json.loads(original_path.read_text(encoding='utf-8'))
            if original.get('status') != 'applied':
                raise VaultError('Only an applied receipt can be revoked.')
            previous = original.get('previous_state') or {}
            decision = {'type': previous.get('type') or 'idea', 'statement_kind': previous.get('statement_kind') or 'unspecified',
                        'domains': list(previous.get('domains') or []), 'topics': list(previous.get('topics') or []),
                        'verification': 'unverified', 'links': [], 'reject_reason': reason}
            meta = dict(note['meta'])
            meta.update({'type': decision['type'], 'statement_kind': decision['statement_kind'],
                         'domains': decision['domains'], 'topics': decision['topics'], 'related': [],
                         'ai_status': 'pending', 'review_ref': None})
            meta.pop('review_ref')
            data = write_document(note, meta)
            validate_note(read_note_bytes(data, note['path']), self.registry)
            receipt = {'receipt_version': 2, 'receipt_id': str(uuid.uuid4()), 'note_id': note_id,
                       'proposal_id': original.get('proposal_id'), 'approved_at': now(), 'action': 'revoke',
                       'revokes': original_id, 'source_revision': sha(note['bytes']), 'proposal_snapshot': original.get('proposal_snapshot'),
                       'status': 'applied', 'previous_state': {k: note['meta'].get(k) for k in APPROVAL_FIELDS - {'review_ref'}},
                       'decision': decision}
            receipt_path = self.path(f'Receipts/{receipt["receipt_id"]}.json')
            receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            atomic_write(note['path'], data, note['bytes'])
            original['status'] = 'revoked'
            original['revoked_by'] = receipt['receipt_id']
            atomic_write(original_path, (json.dumps(original, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
            return receipt['receipt_id']

    def _approve(self, note_id, accepted=None, reject_reason=None, proposal_id=None):
        proposal_path = self.path(f'Reviews/{note_id}.json')
        proposal = json.loads(proposal_path.read_text(encoding='utf-8'))
        if proposal_id is not None and proposal.get('proposal_id') != proposal_id:
            raise VaultError('The proposal changed since it was read; review it again before approving.')
        note = self.find(note_id)
        if (proposal.get('note_id') != note_id or proposal.get('status') != 'pending'
                or proposal.get('privacy') != note['meta']['privacy']
                or proposal.get('input_hash') != sha(note['body']) or proposal.get('source_revision') != sha(note['bytes'])):
            raise VaultError('Stale proposal; original or metadata changed.')
        if proposal.get('vocab_version') != self.registry['vocab_version']:
            raise VaultError('Vocabulary changed; proposal requires review.')
        candidates = self.candidates(note_id)
        allowed = proposal.get('candidate_revisions')
        if not isinstance(allowed, dict) or not set(allowed) <= set(candidates):
            raise VaultError('Candidate snapshot no longer exists.')
        if any(sha(candidates[target]['bytes']) != revision for target, revision in allowed.items()):
            raise VaultError('Candidate content changed; proposal requires review.')
        validate_response(proposal.get('response'), allowed, self.registry)
        response = proposal['response']
        if any(link['target_id'] == note_id for link in response['links']):
            raise VaultError('Self-link is not allowed.')
        if accepted is None:
            selected = response['links']
        else:
            if not isinstance(accepted, list) or len(accepted) != len(set(accepted)) or not set(accepted) <= set(allowed):
                raise VaultError('Invalid accepted target list.')
            selected = [link for link in response['links'] if link['target_id'] in accepted]
        if reject_reason is not None:
            if not isinstance(reject_reason, str) or not reject_reason.strip():
                raise VaultError('Rejection requires a reason.')
            selected = []
        receipt = {'receipt_version': 2, 'receipt_id': str(uuid.uuid4()), 'note_id': note_id,
                   'proposal_id': proposal['proposal_id'], 'approved_at': now(), 'action': 'reject_links' if reject_reason else 'approve_selected',
                   'source_revision': proposal['source_revision'], 'proposal_snapshot': proposal,
                   'status': 'pending', 'previous_state': {k: note['meta'].get(k, [] if k in ('domains', 'topics', 'related') else None) for k in APPROVAL_FIELDS - {'review_ref'}},
                   'decision': {'type': response['type'], 'statement_kind': response['statement_kind'], 'domains': response['domain_ids'],
                                'topics': response['approved_topic_ids'], 'verification': 'unverified', 'links': selected,
                                'reject_reason': reject_reason}}
        receipt_path = self.path(f'Receipts/{receipt["receipt_id"]}.json')
        receipt_path.parent.mkdir(exist_ok=True)
        receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        self.apply_receipt(receipt['receipt_id'], expected_status='pending')
        proposal['status'] = 'consumed'
        proposal['receipt_id'] = receipt['receipt_id']
        atomic_write(proposal_path, (json.dumps(proposal, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        return receipt['receipt_id']

    def apply_receipt(self, receipt_id, expected_status=None):
        check_uuid(receipt_id)
        receipt = json.loads(self.path(f'Receipts/{receipt_id}.json').read_text(encoding='utf-8'))
        note = self.find(receipt['note_id'])
        decision = receipt['decision']
        meta = dict(note['meta'])
        if meta.get('review_ref') == receipt_id:
            return False
        if expected_status is not None and receipt.get('status') != expected_status:
            raise VaultError('Receipt is not in the required state.')
        if receipt.get('status') not in ('pending', 'applied'):
            raise VaultError('Superseded or unknown receipt cannot be applied.')
        if note['meta'].get('review_ref'):
            raise VaultError('A newer or different approval already exists; refusing to overwrite it.')
        proposal = receipt.get('proposal_snapshot')
        if (not isinstance(proposal, dict) or proposal.get('proposal_id') != receipt.get('proposal_id')
                or proposal.get('note_id') != receipt.get('note_id') or proposal.get('source_revision') != receipt.get('source_revision')):
            raise VaultError('Receipt does not bind an immutable proposal snapshot.')
        if (note['meta'].get('review_ref') != receipt_id
                and receipt.get('receipt_version') != 2):
            raise VaultError('Legacy receipt cannot overwrite an already published note.')
        if sha(note['bytes']) != receipt['source_revision']:
            raise VaultError('Source changed; receipt not applied.')
        allowed = proposal.get('candidate_revisions', {})
        validate_response(proposal.get('response'), allowed, self.registry)
        for target, revision in allowed.items():
            if target not in {item['meta']['id'] for item in self.candidates(receipt['note_id']).values()}:
                raise VaultError('Candidate missing; receipt not applied.')
            if sha(self.find(target)['bytes']) != revision:
                raise VaultError('Candidate changed; receipt not applied.')
        meta.update({'type': decision['type'], 'statement_kind': decision['statement_kind'],
                     'domains': decision['domains'], 'topics': decision['topics'], 'ai_status': 'approved',
                     'review_ref': receipt_id, 'related': [f'[[{link["target_id"]}|{safe_title(self.find(link["target_id"]))}]]' for link in decision['links']]})
        data = write_document(note, meta)
        validate_note(read_note_bytes(data, note['path']), self.registry)
        atomic_write(note['path'], data, note['bytes'])
        receipt['status'] = 'applied'
        atomic_write(self.path(f'Receipts/{receipt_id}.json'), (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        return True

    def review_markdown(self, note_id):
        proposal = json.loads(self.path(f'Reviews/{note_id}.json').read_text(encoding='utf-8'))
        response = proposal['response']
        lines = ['# 本地建议 · ' + note_id, '', '> 仅合成实验；所有建议需人阅读。本文不会由 AI 自动批准或执行。',
                 f'- 建议标题：{response["suggested_title"]}', f'- 类型：{response["type"]}',
                 f'- 领域：{", ".join(response["domain_ids"]) or "（空，允许弃权）"}',
                 f'- 主题：{", ".join(response["approved_topic_ids"]) or "（无已批准主题）"}', '', '## 候选链接']
        if not response['links']:
            lines.append('无。无候选或语境不适用是合法结果。')
        for index, link in enumerate(response['links']):
            title = self.find(link['target_id'])['body'].decode('utf-8').splitlines()[0].lstrip('# ')
            lines += [f'### {index + 1}. [[{link["target_id"]}|{title}]]', f'- 关系：{link["relation"]}', f'- 理由：{link["reason"]}']
        lines += ['', '## 人工操作', '',
                  f'本页对应的提议 ID：`{proposal["proposal_id"]}`（批准时必须原样回传）',
                  '', f'全部批准：`python tools/lab.py review {note_id} --proposal {proposal["proposal_id"]} --yes`',
                  f'仅接受某条：`python tools/lab.py review {note_id} --proposal {proposal["proposal_id"]} --accept <候选UUID> --yes`',
                  f'拒绝全部链接：`python tools/lab.py review {note_id} --proposal {proposal["proposal_id"]} --reject-links "语义不匹配" --yes`']
        return '\n'.join(lines) + '\n'

    def _recover(self):
        applied, orphaned, stale = 0, 0, 0
        folder = self.path('Receipts')
        if not folder.exists():
            return {'already_applied': 0, 'replayed_orphaned_receipts': 0, 'marked_stale': 0}
        for path in folder.glob('*.json'):
            receipt = json.loads(path.read_text(encoding='utf-8'))
            note = self.find(receipt['note_id'])
            if note['meta'].get('review_ref') == receipt['receipt_id']:
                applied += 1
                if receipt.get('status') == 'pending' and receipt.get('receipt_version') == 2:
                    receipt['status'] = 'applied'
                    atomic_write(path, (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
            elif receipt.get('status') == 'pending':
                try:
                    self.apply_receipt(receipt['receipt_id'], expected_status='pending')
                    orphaned += 1
                except VaultError:
                    receipt['status'] = 'stale'
                    receipt['stale_reason'] = 'Source, candidates or a newer approval no longer match; not applied.'
                    atomic_write(path, (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
                    stale += 1
        return {'already_applied': applied, 'replayed_orphaned_receipts': orphaned, 'marked_stale': stale}


def validate_response(response, allowed, registry):
    fields = {'suggested_title', 'type', 'statement_kind', 'domain_ids', 'approved_topic_ids', 'topic_suggestions', 'verification', 'links'}
    if not isinstance(response, dict) or set(response) != fields or response['verification'] != 'unverified':
        raise VaultError('Invalid response contract.')
    if not isinstance(response['suggested_title'], str) or not 1 <= len(response['suggested_title']) <= 80:
        raise VaultError('Invalid suggested title.')
    if response['type'] not in TYPES or response['statement_kind'] not in STATEMENTS:
        raise VaultError('Invalid response enum.')
    unique_list(response['domain_ids'], 'domain_ids')
    if len(response['domain_ids']) > 3 or not set(response['domain_ids']) <= {d['id'] for d in registry['domains']}:
        raise VaultError('Invalid response domains.')
    unique_list(response['approved_topic_ids'], 'approved_topic_ids')
    if len(response['approved_topic_ids']) > 5 or not set(response['approved_topic_ids']) <= {t['id'] for t in registry['approved_topics']}:
        raise VaultError('Invalid response topic.')
    if response['topic_suggestions'] != []:
        raise VaultError('New topic suggestions require separate human review.')
    if not isinstance(response['links'], list) or len(response['links']) > 5:
        raise VaultError('Invalid links.')
    seen = set()
    for link in response['links']:
        if (not isinstance(link, dict) or set(link) != {'target_id', 'relation', 'reason'}
                or link['target_id'] not in allowed or link['target_id'] in seen or link['relation'] not in RELATIONS
                or not isinstance(link['reason'], str) or not 1 <= len(link['reason']) <= 160):
            raise VaultError('Invalid or ineligible link.')
        seen.add(link['target_id'])
