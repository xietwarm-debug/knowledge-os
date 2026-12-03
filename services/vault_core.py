"""A conservative Markdown/YAML proposal and human-approval pipeline.

Only a caller-selected, experiment-named vault is written. Original body bytes,
privacy and candidate revisions are checked before every publish.
"""
from __future__ import annotations

import hashlib
import json
import base64
import stat
import tempfile
from pathlib import Path
import re
import uuid
import msvcrt
from contextlib import contextmanager
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FIELDS = {'id', 'schema_version', 'created', 'type', 'domains', 'topics', 'source_kind',
                 'verification', 'understanding', 'ai_status', 'privacy'}
OPTIONAL_FIELDS = {'title', 'statement_kind', 'source_ref', 'aliases', 'review_ref', 'related',
                   'reading_status', 'material_type', 'author', 'source_url',
                   'workspace_role', 'project_status', 'archived', 'archived_from'}
TYPES = {'idea', 'question', 'concept', 'source', 'research'}
STATEMENTS = {'unspecified', 'question', 'opinion', 'hypothesis', 'factual_claim'}
RELATIONS = {'related', 'example_of', 'extends', 'contrasts_with'}
APPROVAL_FIELDS = {'type', 'statement_kind', 'domains', 'topics', 'related', 'review_ref', 'ai_status'}
READING_STATUSES = {'unread', 'reading', 'read', 'mastered'}
MATERIAL_TYPES = {'pdf_ebook', 'webpage', 'video_course', 'local_file'}
PROJECT_STATUSES = {'active', 'paused', 'completed'}
WORKSPACE_ROLES = {'general', 'learning', 'research', 'project'}


class VaultError(ValueError):
    """Refusal with no private content embedded."""


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_hash(obj):
    return sha(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8'))


def contains_term(text, term):
    """ASCII aliases such as AI must stand alone even when adjacent to Chinese."""
    if term.isascii():
        return re.search(r'(?<![a-z0-9_])' + re.escape(term) + r'(?![a-z0-9_])',
                         text, flags=re.IGNORECASE | re.ASCII) is not None
    return term.casefold() in text.casefold()


def scalar(value):
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, list):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def split_document(data):
    # F06: accept a UTF-8 BOM as Obsidian and many editors emit it.
    if data.startswith(b'\xef\xbb\xbf'):
        data = data[3:]
    if not data.startswith(b'---\n') and not data.startswith(b'---\r\n'):
        raise VaultError('Expected UTF-8 Markdown frontmatter.')
    newline = b'\r\n' if data.startswith(b'---\r\n') else b'\n'
    match = re.search(br'(?:\r?\n)---[ \t]*(?:\r?\n)', data)
    if not match:
        raise VaultError('Unclosed frontmatter.')
    end = match.start()
    body_start = match.end()
    return data[:end].decode('utf-8'), data[body_start:], newline


def yaml_scalar(value):
    """Parse the YAML subset Obsidian Properties writes (F06).

    Accepts: quoted strings ("x" / 'x'), true/false/null, integers, floats,
    bare strings, and inline lists. Block lists are handled by the caller.
    """
    v = value.strip()
    if v == '' or v == '~' or v.lower() == 'null':
        return None
    if v.startswith('"') and v.endswith('"') and len(v) >= 2:
        return json.loads(v)
    if v.startswith("'") and v.endswith("'") and len(v) >= 2:
        return v[1:-1].replace("''", "'")
    if v.startswith('[') and v.endswith(']'):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [yaml_scalar(x) for x in _split_inline(inner)]
    if v in ('true', 'True'):
        return True
    if v in ('false', 'False'):
        return False
    for conv in (int, float):
        try:
            return conv(v)
        except ValueError:
            pass
    return v


def _split_inline(text):
    out, buf, quote, depth = [], '', None, 0
    for ch in text:
        if quote:
            buf += ch
            if ch == quote:
                quote = None
            continue
        if ch in ('"', "'"):
            quote = ch; buf += ch; continue
        if ch == '[':
            depth += 1
        elif ch == ']':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(buf); buf = ''
            continue
        buf += ch
    if buf.strip():
        out.append(buf)
    return out


def parse_meta(frontmatter):
    """Restricted standard YAML: flat scalars, inline lists, block lists (F06).

    Unknown keys are kept (not rejected) so the human can deal with them later;
    schema validation decides which are allowed where. Comments and anchors are
    not supported and are rejected rather than guessed.
    """
    meta = {}
    lines = frontmatter.splitlines()[1:]
    i = 0
    while i < len(lines):
        line = lines[i].rstrip('\r')
        if not line.strip() or line.lstrip().startswith('#'):
            i += 1; continue
        if line.lstrip().startswith(('*', '&')):
            raise VaultError('YAML anchors/aliases are not supported.')
        key, sep, value = line.partition(':')
        key = key.strip()
        if not sep or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', key) or key in meta:
            raise VaultError('Duplicate or malformed frontmatter key.')
        value = value.strip()
        if value.startswith('&') or value.startswith('*'):
            raise VaultError('YAML anchors/aliases are not supported.')
        if value == '' or value == '|' or value == '>':
            # Block list or block scalar follows.
            items = []
            j = i + 1
            while j < len(lines) and (lines[j].startswith('  ') or lines[j].startswith('\t') or lines[j].startswith('- ')):
                item = lines[j].strip()
                if item.startswith('- '):
                    items.append(yaml_scalar(item[2:]))
                elif item.startswith('-'):
                    items.append(yaml_scalar(item[1:]))
                else:
                    # continuation of a block scalar: keep raw text
                    items.append(item)
                j += 1
            if value in ('|', '>'):
                meta[key] = '\n'.join(str(x) for x in items)
            else:
                meta[key] = items
            i = j
            continue
        meta[key] = yaml_scalar(value)
        i += 1
    return meta


def read_note_bytes(data, path):
    front, body, newline = split_document(data)
    return {'path': path, 'bytes': data, 'meta': parse_meta(front), 'body': body, 'newline': newline, 'unknown': {}}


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
    known = SCHEMA_FIELDS | OPTIONAL_FIELDS
    if not SCHEMA_FIELDS <= set(meta):
        raise VaultError('Missing required note fields.')
    # F06: unknown properties are preserved for human review, not rejected.
    extra = {k: v for k, v in meta.items() if k not in known}
    for k in extra:
        meta.pop(k, None)
    note['unknown'] = {**(note.get('unknown') or {}), **extra}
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
        # Accepts a legacy UUID target or a real vault path (R4); existence is
        # checked by Vault.resolve_link / relink, which have vault access.
        if not re.fullmatch(r'\[\[[^\[\]\r\n|]+(?:\|[^\]\r\n]*)?\]\]', str(link)):
            raise VaultError('Invalid published link.')


def write_document(note, meta):
    # Preserve unknown properties the human authored (F06).
    full = dict(note.get('unknown') or {})
    full.update(meta)
    lines = ['---'] + [f'{key}: {scalar(full[key])}' for key in full] + ['---']
    new_front = note['newline'].decode().join(lines).encode('utf-8')
    return new_front + note['newline'] + note['body']


def _windows_exclusive_lock(handle):
    """Take an OS-level exclusive byte-range lock on an open file handle (Windows).

    While held, another process (including the Obsidian editor) cannot open the
    file for writing; its save fails instead of silently overwriting ours.
    Returns a ctypes OVERLAPPED that must stay alive until release.
    """
    import ctypes
    from ctypes import wintypes

    class OVERLAPPED(ctypes.Structure):
        _fields_ = [('Internal', ctypes.c_size_t), ('InternalHigh', ctypes.c_size_t),
                    ('Offset', wintypes.DWORD), ('OffsetHigh', wintypes.DWORD), ('hEvent', wintypes.HANDLE)]

    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.LockFileEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                                   wintypes.DWORD, ctypes.POINTER(OVERLAPPED)]
    kernel32.LockFileEx.restype = wintypes.BOOL
    overlapped = OVERLAPPED()
    # LockFileEx(flags=EXCLUSIVE|FAIL_IMMEDIATELY, reserved=0, nBytes=MAX)
    ok = kernel32.LockFileEx(wintypes.HANDLE(msvcrt.get_osfhandle(handle.fileno())), 0x3, 0,
                             0xFFFFFFFF, 0, ctypes.byref(overlapped))
    if not ok:
        raise VaultError('Conflict: the note is open in another program; close it before approving.')
    return overlapped


def _windows_release_lock(handle, overlapped):
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.UnlockFileEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    kernel32.UnlockFileEx(wintypes.HANDLE(msvcrt.get_osfhandle(handle.fileno())), 0, 0xFFFFFFFF, 0, ctypes.byref(overlapped))


def atomic_write(path, data, expected=None):
    """Replace `path` with `data` only if it still equals `expected`.

    Guarantees and non-guarantees (F01):
    - The source is held under an exclusive OS lock from the final check until
      after the rename, so an editor save in that window FAILS rather than
      overwriting our result, and our rename cannot clobber an editor save.
    - Single replace is atomic on NTFS for the rename itself.
    - Only flush() is called; fsync and power-loss durability are NOT proven.
    - A conflict keeps every competing version beside the note and reports it.
    """
    if expected is not None and path.read_bytes() != expected:
        raise VaultError('File changed during approval; nothing written.')
    temp = path.with_name('.' + path.name + f'.{uuid.uuid4().hex}.kos-tmp')
    try:
        with temp.open('xb') as handle:
            handle.write(data)
            handle.flush()
        guard = None
        if expected is not None and path.exists():
            # Hold an exclusive OS lock across check + write so an editor save in
            # the window FAILS instead of racing us. We write in place (not via
            # rename) because Windows refuses to rename over a locked file.
            source = path.open('r+b')
            try:
                guard = _windows_exclusive_lock(source)
                source.seek(0)
                current = source.read()
                if current != expected:
                    if current == b'':
                        # A competing writer truncated the file before its own write
                        # failed on our lock. Restore the last known-good bytes.
                        source.seek(0); source.write(expected); source.truncate(); source.flush()
                        current = expected
                    preserve_conflict(path, expected, current, data)
                    raise VaultError('Conflict: the file was edited while approval was running. '
                                     'Both versions were kept beside the note; nothing was overwritten.')
                source.seek(0)
                source.write(data)
                source.truncate()
                source.flush()
            finally:
                if guard is not None:
                    _windows_release_lock(source, guard)
                source.close()
        else:
            temp.replace(path)
    finally:
        if temp.exists():
            temp.unlink()


def preserve_conflict(path, ours, theirs, pending):
    """Keep every competing version; never silently drop an edit."""
    folder = path.parent / (path.stem + '.conflict')
    folder.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    (folder / f'{stamp}.editor.md').write_bytes(theirs)
    (folder / f'{stamp}.approval.md').write_bytes(pending)
    (folder / f'{stamp}.expected.md').write_bytes(ours)


JOURNAL_VERSION = 2
JOURNAL_ACTIONS = {'approve', 'revoke', 'relink'}
JOURNAL_FIELDS = {'journal_version', 'journal_id', 'receipt_id', 'note_id', 'note_relpath',
                  'action', 'original_sha', 'original_b64', 'new_sha', 'new_b64', 'created_at'}
# A receipt in one of these states is finished business and must never be replayed.
TERMINAL_RECEIPT_STATES = {'stale', 'conflict', 'revoked', 'superseded'}


class BundleIncomplete(VaultError):
    """A conflict bundle could not be persisted completely (E01).

    Raised instead of finalising the event, so the caller keeps the active
    transaction and can retry once the underlying fault is gone.
    """


def store_version_blob(entry, data):
    """Persist `data` at `<entry>/versions/<sha256>.bin`, verified (E01).

    An existing file is never trusted because of its name: its real bytes are
    re-hashed. A copy that does not match is quarantined as evidence and
    regenerated from the trusted input. Publishing is staging -> verify ->
    atomic replace, so a torn write can never appear complete.
    """
    entry = Path(entry)
    versions = entry / 'versions'
    versions.mkdir(parents=True, exist_ok=True)
    digest = sha(data)
    target = versions / f'{digest}.bin'

    if target.exists():
        if blob_is_intact(target, digest, len(data)):
            return target, 'existing'
        quarantine_blob(entry, target, digest)

    staging = versions / f'.staging-{uuid.uuid4().hex}.bin'
    try:
        staging.write_bytes(data)
        staged = staging.read_bytes()
        if len(staged) != len(data) or sha(staged) != digest:
            raise BundleIncomplete(
                f'Conflict copy for {digest[:12]} failed its integrity check after writing.')
        staging.replace(target)
    except OSError as exc:
        raise BundleIncomplete(f'Conflict copy for {digest[:12]} could not be written: {exc}') from None
    finally:
        try:
            if staging.exists():
                staging.unlink()
        except OSError:
            pass
    return target, 'created'


def blob_is_intact(path, digest, size):
    """True only when the file exists AND its real bytes match size and digest."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return False
    return len(data) == size and sha(data) == digest


def quarantine_blob(entry, path, digest):
    """Keep a damaged copy as evidence instead of deleting or trusting it."""
    damaged = Path(entry) / 'damaged'
    damaged.mkdir(parents=True, exist_ok=True)
    try:
        Path(path).replace(damaged / f'{digest}.{uuid.uuid4().hex[:8]}.bin')
    except OSError as exc:
        raise BundleIncomplete(f'A damaged conflict copy could not be isolated: {exc}') from None


def verify_bundle_observations(entry, observations):
    """Return the observation roles whose stored copy is not verifiable."""
    bad = []
    for obs in observations:
        blob = Path(entry) / obs['file']
        if not blob_is_intact(blob, obs['sha'], obs['bytes']):
            bad.append(obs['role'])
    return bad


class Journal:
    """Durable write-ahead record of one note transaction (R1/C01).

    Holds BOTH the original bytes and the intended new bytes, so recovery never
    has to parse a half-written note to reconstruct it. A journal is untrusted
    persistent input: `load` validates schema, identity and the SHA binding.
    """

    def __init__(self, vault, receipt_id, note, new_data, action, journal_id=None):
        assert action in JOURNAL_ACTIONS
        self.journal_id = journal_id or str(uuid.uuid4())
        rel = note['path'].relative_to(vault.root).as_posix()
        self.data = {'journal_version': JOURNAL_VERSION, 'journal_id': self.journal_id,
                     'receipt_id': receipt_id, 'note_id': note['meta']['id'],
                     'note_relpath': rel, 'action': action,
                     'original_sha': sha(note['bytes']), 'original_b64': base64.b64encode(note['bytes']).decode('ascii'),
                     'new_sha': sha(new_data), 'new_b64': base64.b64encode(new_data).decode('ascii'),
                     'created_at': now()}

    @property
    def path_name(self):
        return f'{self.journal_id}.json'

    @staticmethod
    def load(path):
        """Parse and validate a journal file. Raises VaultError on any inconsistency."""
        path = Path(path)
        try:
            obj = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise VaultError('Journal is unreadable JSON.') from None
        if not isinstance(obj, dict) or set(obj) != JOURNAL_FIELDS:
            raise VaultError('Journal schema mismatch.')
        if obj['journal_version'] != JOURNAL_VERSION:
            raise VaultError('Unsupported journal version.')
        for key in ('journal_id', 'receipt_id', 'note_id'):
            check_uuid(obj[key])
        if path.stem != obj['journal_id']:
            raise VaultError('Journal file name does not match its journal_id.')
        if obj['action'] not in JOURNAL_ACTIONS:
            raise VaultError('Unknown journal action.')
        rel = obj['note_relpath']
        if (not isinstance(rel, str) or not rel or '\\' in rel or '..' in Path(rel).parts
                or Path(rel).is_absolute()):
            raise VaultError('Journal note path is not a safe relative path.')
        try:
            original = base64.b64decode(obj['original_b64'], validate=True)
            new = base64.b64decode(obj['new_b64'], validate=True)
        except (ValueError, TypeError):
            raise VaultError('Journal byte payload is not valid base64.') from None
        if sha(original) != obj['original_sha']:
            raise VaultError('Journal original bytes do not match their digest.')
        if sha(new) != obj['new_sha']:
            raise VaultError('Journal intended bytes do not match their digest.')
        obj['original'] = original
        obj['new'] = new
        return obj


def write_journal(path, journal):
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, (json.dumps(journal.data, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))


def plain_text(value, limit=160):
    """Render a model-controlled field as inert plain text (F07).

    Neutralises Markdown links/images/embeds/HTML, wikilinks and line breaks so
    a hostile suggestion cannot make the review page fetch or execute anything.
    """
    s = str(value)
    s = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', s)          # ![alt](url)
    s = re.sub(r'\[\[([^\]|]*)(?:\|([^\]]*))?\]\]', lambda m: (m.group(2) or m.group(1) or ''), s)  # [[target|label]]
    s = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', s)      # [text](url)
    s = re.sub(r'<[^>]+>', '', s)                        # <tags>
    s = s.replace('\\', '\\\\').replace('`', "'").replace('*', '\\*').replace('_', '\\_').replace('#', '\\#')
    s = re.sub(r'\s*\n\s*', ' ', s).replace('\r', ' ')
    return s.strip()[:limit]


def safe_title(note):
    lines = note['body'].decode('utf-8').splitlines()
    title = next((line.lstrip('# ').strip() for line in lines if line.strip()), note['meta']['id'])
    explicit = note['meta'].get('title')
    if isinstance(explicit, str) and explicit.strip():
        title = explicit.strip()
    return title.replace('[', '（').replace(']', '）').replace('|', '／').replace('\r', ' ').replace('\n', ' ')[:80]


def register_filename(seen_lower, name):
    """Track lower-cased file names; refuse case-only collisions (POSIX relevance)."""
    lower = name.lower()
    if lower in seen_lower and seen_lower[lower] != name:
        raise VaultError(f'Case-only filename collision: {seen_lower[lower]} / {name}.')
    seen_lower[lower] = name


def is_reparse_point(path):
    """True for symlinks, Windows Junctions and cloud placeholders.

    Checked with lstat on the unresolved path, BEFORE any resolve(), so a
    link cannot be laundered into a real path first (F04).
    """
    try:
        info = Path(path).lstat()
    except OSError:
        return False
    attrs = getattr(info, 'st_file_attributes', 0)
    reparse_bit = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)
    return stat.S_ISLNK(info.st_mode) or bool(attrs & reparse_bit)


def has_reparse_ancestor(path, stop):
    """Any link between `stop` (exclusive) and `path` (inclusive) is a boundary violation."""
    p = Path(path).absolute()
    stop = Path(stop).absolute()
    while True:
        if is_reparse_point(p):
            return True
        if p == stop or p.parent == p:
            return False
        p = p.parent


class Vault:
    def __init__(self, path, allowed_roots=None):
        raw = Path(path)
        if not raw.is_dir():
            raise VaultError('Only an existing Knowledge OS vault directory is permitted.')
        resolved = raw.resolve()
        # Check every ancestor of the unresolved path before trusting `resolved`.
        if has_reparse_ancestor(raw, resolved.parent) or is_reparse_point(resolved):
            raise VaultError('Vault root or an ancestor is a link/junction; refused.')
        self.root = resolved

        manifest_path = self.root / 'System' / 'VAULT_MANIFEST.json'
        if manifest_path.is_file() and not is_reparse_point(manifest_path):
            if allowed_roots is not None and not any(resolved.is_relative_to(Path(r).resolve()) for r in allowed_roots):
                raise VaultError('This vault is not under an allowed root.')
            try:
                manifest = json.loads(self.safe_read(self.path('System/VAULT_MANIFEST.json')))
            except (OSError, ValueError):
                raise VaultError('Personal vault manifest unreadable; refused.') from None
            if (manifest.get('product') != 'knowledge-os'
                    or manifest.get('mode') != 'personal'
                    or manifest.get('managed_by_knowledge_os') is not True):
                raise VaultError('Not a valid Knowledge OS personal vault manifest.')
            self.mode = 'personal'
            self.synthetic_only = False
            self.instance_id = manifest.get('instance_id', 'personal')
        else:
            # Name is necessary but never sufficient: the instance must also be
            # registered under an allowed root and carry a valid experiment marker.
            if raw.name != 'Knowledge-OS-Lab':
                raise VaultError('Only an existing directory named Knowledge-OS-Lab is permitted.')
            if allowed_roots is None:
                # Only the project tree. Never the system temp dir: an arbitrary
                # same-named directory elsewhere must not be accepted (F04).
                allowed_roots = [ROOT]
            if not any(resolved.is_relative_to(Path(r).resolve()) for r in allowed_roots):
                raise VaultError('This vault is not under an allowed experiment root.')
            marker_path = self.path('System/EXPERIMENT.json')
            try:
                marker = json.loads(self.safe_read(marker_path))
            except (OSError, ValueError):
                raise VaultError('Experiment marker missing or unreadable; refused.') from None
            if marker.get('name') != 'Knowledge-OS-Lab' or marker.get('synthetic_only') is not True:
                raise VaultError('Not a registered synthetic experiment instance.')
            self.mode = 'lab'
            self.synthetic_only = True
            self.instance_id = marker.get('instance_id', 'lab')

        try:
            self.registry = json.loads(self.safe_read(self.path('System/taxonomy.json')))
        except VaultError:
            raise
        except (OSError, ValueError):
            raise VaultError('Taxonomy missing or unreadable.') from None
        lock = self.path('System/lab.lock')
        if is_reparse_point(lock):
            raise VaultError('Lock file is a link; refused.')
        lock.touch(exist_ok=True)

    def safe_read(self, path):
        """Text read through the same byte-level boundary check."""
        return self.read_bytes(path).decode('utf-8')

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
        raw = self.root / relative
        # Reject links at any level before resolve() can launder them (F04).
        if has_reparse_ancestor(raw, self.root) or is_reparse_point(raw):
            raise VaultError('Refusing a path that crosses a link/junction.')
        path = raw.resolve()
        if not path.is_relative_to(self.root):
            raise VaultError('Unsafe relative vault path.')
        return path

    def read_bytes(self, path):
        """Byte read with the same link/junction boundary as text reads."""
        path = Path(path).absolute()
        if not path.is_relative_to(self.root) or has_reparse_ancestor(path, self.root):
            raise VaultError('Refusing to read through a link/junction or outside the vault.')
        return path.read_bytes()

    def _index_by_id(self, directories=('Inbox', 'Notes', 'Sources')):
        """Map in-file UUID -> path across the vault (F06).

        Identity is the UUID inside the file, never the file name, so rename and
        move are transparent. Duplicate IDs and case-only collisions are refused.

        R3: a file that cannot be parsed (no frontmatter, empty, template) is an
        *unregistered native note*. It is queued for registration and never
        blocks the registered notes around it.
        """
        index, seen_lower, unregistered = {}, {}, []
        for directory in directories:
            folder = self.path(directory)
            if not folder.exists():
                continue
            for name in sorted(p.name for p in folder.iterdir()):
                if not name.lower().endswith('.md'):
                    continue
                register_filename(seen_lower, name)
                path = self.path(f'{directory}/{name}')
                try:
                    note = read_note_bytes(self.read_bytes(path), path)
                except VaultError:
                    unregistered.append(f'{directory}/{name}')
                    continue
                note_id = note['meta'].get('id')
                if not isinstance(note_id, str):
                    unregistered.append(f'{directory}/{name}')
                    continue
                if note_id in index:
                    raise VaultError(f'Duplicate note ID across files: {index[note_id].name} / {name}.')
                index[note_id] = path
        self._unregistered = unregistered
        return index

    def pending_registrations(self):
        """Files waiting for a UUID, in a stable order (R3)."""
        self._index_by_id()
        return list(self._unregistered)

    def find(self, note_id, *, include_archived=False):
        check_uuid(note_id)
        dirs = ('Inbox', 'Notes', 'Sources', 'Archive') if include_archived else ('Inbox', 'Notes', 'Sources')
        path = self._index_by_id(dirs).get(note_id)
        if path is None:
            raise VaultError('Note not found.')
        note = read_note_bytes(self.read_bytes(path), path)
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
            for name in sorted(p.name for p in folder.iterdir()):
                if not name.endswith('.md'):
                    continue
                path = self.path(f'{directory}/{name}')   # per-file boundary check
                data = self.read_bytes(path)
                if not data.removeprefix(b'\xef\xbb\xbf').startswith((b'---\n', b'---\r\n')):
                    continue  # An ordinary Markdown file is not a registered candidate.
                note = read_note_bytes(data, path)
                if 'id' not in note['meta']:
                    continue
                validate_note(note, self.registry)
                note_id = note['meta']['id']
                if note_id == exclude_id:
                    continue
                if note_id in result:
                    raise VaultError('Duplicate note ID.')
                result[note_id] = note
        return result

    def register(self, relative, privacy='private'):
        """F05: give a plain Markdown file written in Obsidian a persistent UUID.

        The user's file name and body bytes are kept. Re-running is idempotent:
        an already-registered file returns its existing ID untouched.
        """
        path = self.path(relative)
        if not path.exists() or path.suffix.lower() != '.md':
            raise VaultError('Register expects an existing .md file inside the vault.')
        if not path.is_relative_to(self.root / 'Inbox'):
            raise VaultError('Register only accepts files in Inbox/.')
        data = self.read_bytes(path)
        has_front = data.lstrip(b'\xef\xbb\xbf').startswith(b'---')
        if has_front:
            front, body, newline = split_document(data)
            meta = parse_meta(front)
        else:
            front, body, newline, meta = '', data, b'\n', {}
        existing = meta.get('id')
        if isinstance(existing, str) and existing:
            check_uuid(existing)   # already registered: idempotent
            return {'note_id': existing, 'status': 'already_registered', 'path': relative}
        if existing is not None:
            raise VaultError('Frontmatter has a non-string id; fix it by hand.')
        note_id = str(uuid.uuid4())
        # Fill any empty/placeholder values the template left behind.
        for key, default in (('schema_version', 1), ('type', 'idea'), ('domains', []), ('topics', []),
                             ('verification', 'unverified'), ('understanding', 'not_assessed'),
                             ('ai_status', 'pending'), ('privacy', privacy)):
            if meta.get(key) in (None, '', []):
                meta[key] = default
        meta['created'] = meta.get('created') if isinstance(meta.get('created'), str) and meta.get('created') else now()
        meta['privacy'] = privacy
        meta['source_kind'] = 'personal' if privacy == 'private' else 'synthetic'
        meta.setdefault('title', path.stem)
        meta['id'] = note_id
        unknown = {k: v for k, v in meta.items() if k not in SCHEMA_FIELDS | OPTIONAL_FIELDS}
        for k in unknown:
            meta.pop(k, None)
        note = {'newline': newline, 'body': body, 'unknown': unknown, 'meta': meta}
        validate_note(note, self.registry)
        atomic_write(path, write_document(note, meta), data)
        return {'note_id': note_id, 'status': 'registered', 'path': relative}

    def capture(self, raw, privacy='private', *, readable_name=False, title=None):
        if privacy not in ('private', 'synthetic') or not isinstance(raw, str) or not raw.strip():
            raise VaultError('Capture requires nonempty text and private/synthetic privacy.')
        if len(raw.encode('utf-8')) > 65536:
            raise VaultError('Capture exceeds 64 KiB.')
        note_id = str(uuid.uuid4())
        meta = {'id': note_id, 'schema_version': 1, 'created': now(), 'type': 'idea', 'domains': [],
                'topics': [], 'source_kind': 'synthetic' if privacy == 'synthetic' else 'personal',
                'verification': 'unverified', 'understanding': 'not_assessed', 'ai_status': 'pending', 'privacy': privacy}
        if title is not None:
            if not isinstance(title, str) or len(title) > 80 or any(ord(c) < 32 for c in title):
                raise VaultError('标题须为一行，最多 80 个字符。')
            title = title.strip()
            if title:
                meta['title'] = title
        body = raw.encode('utf-8')
        stem = note_id
        if readable_name:
            first_line = title or raw.strip().splitlines()[0]
            stem = re.sub(r'[<>:"/\\|?*#^\[\]\x00-\x1f]', ' ', first_line)
            stem = ' '.join(stem.split())[:48].strip(' .') or '随手记'
            if re.match(r'^(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\.|$)', stem, re.I):
                stem = '笔记 ' + stem
        document = write_document({'newline': b'\n', 'body': body}, meta)
        for number in range(1, 10001):
            name = stem if number == 1 else f'{stem}（{number}）'
            path = self.path(f'Inbox/{name}.md')
            path.parent.mkdir(exist_ok=True)
            try:
                with path.open('xb') as handle:
                    handle.write(document)
            except FileExistsError:
                continue
            return note_id
        raise VaultError('同名笔记过多，请调整开头后重试。')

    def recall(self, raw, exclude_id):
        candidates = self.candidates(exclude_id)
        scores = {}
        # A book-title citation can identify a registered source with no topics.
        cited = set(re.findall(r'《([^《》\r\n]+)》', raw))
        direct = {nid for nid, note in candidates.items() if note['meta']['type'] == 'source'
                  and (note['path'].stem in cited or safe_title(note) in cited)}
        # Explicit names also work for cards outside the controlled topic list.
        # Short/common terms and aliases shared by multiple cards cannot establish identity.
        names = {}
        for nid, note in candidates.items():
            aliases = note['meta'].get('aliases', [])
            if not isinstance(aliases, list):
                aliases = [aliases]
            for name in (safe_title(note), *aliases):
                if isinstance(name, str) and len(name.strip()) >= 3 and contains_term(raw, name):
                    names.setdefault(name.casefold(), set()).add(nid)
        suppressed = set()
        for topic in self.registry['approved_topics']:
            if topic.get('status', 'active') == 'deprecated':
                continue
            matched = [term for term in [topic['label'], *topic.get('aliases', []), *topic.get('triggers', [])] if contains_term(raw, term)]
            if any(cue in raw for cue in topic.get('negative', [])):
                suppressed.update(nid for nid, note in candidates.items()
                                  if topic['id'] in note['meta'].get('topics', [])
                                  or safe_title(note) == topic['label'])
                continue
            if not matched:
                continue
            for note_id, note in candidates.items():
                meta = note['meta']
                if topic['id'] in meta.get('topics', []) or any(contains_term(note['body'].decode('utf-8') + str(meta.get('aliases', [])), term) for term in [topic['label'], *topic.get('aliases', [])]):
                    scores[note_id] = max(scores.get(note_id, 0), sum(len(x) for x in matched))
        for name, ids in names.items():
            if len(ids) == 1:
                nid, = ids
                if nid not in suppressed:
                    scores[nid] = max(scores.get(nid, 0), len(name))
        # Secondary conservative CJK bigram recall on distinctive candidate titles (V0.2).
        # Only considers 2-char CJK bigrams unique to a single non-suppressed candidate title,
        # requiring >= 2 distinct hits so generic words or shared aliases never cause false links.
        cjk_stop = {'什么', '为什么', '如何', '怎样', '可以', '能够', '应该', '问题', '笔记', '研究', '概念', '记录', '理解', '方法', '合成', '测试', '关于', '一个', '这个', '那个', '我们', '自己'}
        def _cjk_bigrams(text):
            chunks = re.findall(r'[\u4e00-\u9fff]{2,}', text or '')
            out = set()
            for chunk in chunks:
                for idx in range(len(chunk) - 1):
                    bg = chunk[idx:idx + 2]
                    if bg not in cjk_stop:
                        out.add(bg)
            return out
        raw_bgs = _cjk_bigrams(raw)
        if raw_bgs and len(direct | scores.keys()) < 5:
            bg_owners = {}
            for nid, note in candidates.items():
                if nid in suppressed:
                    continue
                for bg in _cjk_bigrams(safe_title(note)):
                    bg_owners.setdefault(bg, set()).add(nid)
            unique_hits = {}
            for bg in raw_bgs:
                owners = bg_owners.get(bg)
                if owners and len(owners) == 1:
                    only_nid = next(iter(owners))
                    unique_hits[only_nid] = unique_hits.get(only_nid, 0) + 1
            for nid, cnt in unique_hits.items():
                if cnt >= 2 and nid not in scores:
                    scores[nid] = cnt
        return sorted(direct | scores.keys(), key=lambda nid: (nid not in direct, -scores.get(nid, 0), nid))[:5]

    @staticmethod
    def _safe_stem(name, fallback='笔记'):
        stem = re.sub(r'[<>:"/\\|?*#^\[\]\x00-\x1f]', ' ', str(name or ''))
        stem = ' '.join(stem.split())[:60].strip(' .') or fallback
        if re.match(r'^(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\.|$)', stem, re.I):
            stem = '笔记 ' + stem
        return stem

    def create_note(self, title, body, *, kind='concept', domains=(), topics=(),
                    privacy='private', folder=None, extra_meta=None):
        """Create a registered Markdown note (V0.2 unified knowledge management)."""
        if kind not in TYPES:
            raise VaultError('不支持的笔记类型。')
        if privacy not in ('private', 'synthetic'):
            raise VaultError('不支持的隐私设置。')
        if not isinstance(title, str) or not title.strip() or len(title.strip()) > 80:
            raise VaultError('标题须为 1 到 80 个字符。')
        if not isinstance(body, str):
            raise VaultError('正文格式无效。')
        if len(body.encode('utf-8')) > 262144:
            raise VaultError('单篇笔记内容过长。')
        clean_title = title.strip()
        target_folder = folder or ('Inbox' if kind == 'idea' else 'Sources' if kind == 'source' else 'Notes')
        if target_folder not in ('Inbox', 'Notes', 'Sources'):
            raise VaultError('不支持的目标目录。')
        valid_domains = {d['id'] for d in self.registry['domains']}
        valid_topics = {t['id'] for t in self.registry['approved_topics']}
        dom_list = list(dict.fromkeys(domains or []))
        top_list = list(dict.fromkeys(topics or []))
        if len(dom_list) > 3 or not set(dom_list) <= valid_domains:
            raise VaultError('领域最多选择 3 个且须为有效领域。')
        if len(top_list) > 5 or not set(top_list) <= valid_topics:
            raise VaultError('主题最多选择 5 个且须为已批准主题。')
        note_id = str(uuid.uuid4())
        meta = {
            'id': note_id,
            'title': clean_title,
            'schema_version': 1,
            'created': now(),
            'type': kind,
            'domains': dom_list,
            'topics': top_list,
            'source_kind': 'synthetic' if privacy == 'synthetic' else 'personal',
            'verification': 'unverified',
            'understanding': 'not_assessed',
            'ai_status': 'approved' if (dom_list or top_list or kind in ('concept', 'source', 'research')) else 'pending',
            'privacy': privacy,
        }
        if extra_meta:
            for k, v in extra_meta.items():
                if k in OPTIONAL_FIELDS and v is not None and v != '':
                    meta[k] = v
        note_obj = {'newline': b'\n', 'body': body.encode('utf-8'), 'meta': meta}
        validate_note(note_obj, self.registry)
        document = write_document(note_obj, meta)
        stem = self._safe_stem(clean_title)
        with self.locked():
            for number in range(1, 10001):
                name = stem if number == 1 else f'{stem}（{number}）'
                path = self.path(f'{target_folder}/{name}.md')
                path.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with path.open('xb') as handle:
                        handle.write(document)
                except FileExistsError:
                    continue
                return {'note_id': note_id, 'path': path.relative_to(self.root).as_posix(), 'title': clean_title}
        raise VaultError('同名笔记过多，请换一个标题。')

    def update_metadata(self, note_id, changes, *, reason='手动整理'):
        """Update managed frontmatter fields directly while preserving body bytes 100%."""
        with self.locked():
            note = self.find(note_id)
            before_body = note['body']
            meta = dict(note['meta'])
            previous = {k: meta.get(k) for k in ('title', 'type', 'domains', 'topics', 'aliases',
                                                 'understanding', 'verification', 'ai_status',
                                                 'reading_status', 'project_status', 'workspace_role')}
            if 'title' in changes and changes['title'] is not None:
                t = str(changes['title']).strip()
                if not t or len(t) > 80:
                    raise VaultError('标题须为 1 到 80 个字符。')
                meta['title'] = t
            if 'type' in changes and changes['type'] is not None:
                if changes['type'] not in TYPES:
                    raise VaultError('不支持的笔记类型。')
                meta['type'] = changes['type']
            if 'statement_kind' in changes and changes['statement_kind'] is not None:
                if changes['statement_kind'] not in STATEMENTS:
                    raise VaultError('不支持的语句性质。')
                meta['statement_kind'] = changes['statement_kind']
            if 'domains' in changes and changes['domains'] is not None:
                meta['domains'] = list(dict.fromkeys(changes['domains']))
            if 'topics' in changes and changes['topics'] is not None:
                meta['topics'] = list(dict.fromkeys(changes['topics']))
            if 'aliases' in changes and changes['aliases'] is not None:
                meta['aliases'] = list(dict.fromkeys(str(a).strip() for a in changes['aliases'] if str(a).strip()))
            if 'understanding' in changes and changes['understanding'] is not None:
                if changes['understanding'] not in {'not_assessed', 'can_explain', 'can_apply'}:
                    raise VaultError('不支持的掌握度状态。')
                meta['understanding'] = changes['understanding']
            if 'verification' in changes and changes['verification'] is not None:
                if changes['verification'] not in {'unverified', 'supported', 'disputed'}:
                    raise VaultError('不支持的核实状态。')
                meta['verification'] = changes['verification']
            if 'reading_status' in changes and changes['reading_status'] is not None:
                if changes['reading_status'] not in READING_STATUSES:
                    raise VaultError('不支持的阅读状态。')
                meta['reading_status'] = changes['reading_status']
            if 'project_status' in changes and changes['project_status'] is not None:
                if changes['project_status'] not in PROJECT_STATUSES:
                    raise VaultError('不支持的项目状态。')
                meta['project_status'] = changes['project_status']
            if 'workspace_role' in changes and changes['workspace_role'] is not None:
                if changes['workspace_role'] not in WORKSPACE_ROLES:
                    raise VaultError('不支持的工作台归属。')
                meta['workspace_role'] = changes['workspace_role']
            if changes.get('mark_approved') or (meta.get('ai_status') == 'pending' and (meta['domains'] or meta['topics'])):
                meta['ai_status'] = 'approved'
            new_data = write_document(note, meta)
            checked = read_note_bytes(new_data, note['path'])
            validate_note(checked, self.registry)
            if checked['body'] != before_body:
                raise VaultError('正文校验异常，已中止写入。')
            atomic_write(note['path'], new_data, note['bytes'])
            receipt = {
                'receipt_version': 2,
                'receipt_id': str(uuid.uuid4()),
                'note_id': note_id,
                'approved_at': now(),
                'action': 'manual_edit',
                'reason': str(reason or '手动整理')[:160],
                'source_revision': sha(note['bytes']),
                'applied_revision': sha(new_data),
                'status': 'applied',
                'previous_state': previous,
                'decision': {'type': meta['type'], 'domains': meta['domains'], 'topics': meta['topics']},
            }
            receipt_path = self.path(f'Receipts/{receipt["receipt_id"]}.json')
            receipt_path.parent.mkdir(exist_ok=True)
            atomic_write(receipt_path, (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
            return {'note_id': note_id, 'receipt_id': receipt['receipt_id'], 'meta': meta,
                    'path': note['path'].relative_to(self.root).as_posix()}

    def rename_note(self, note_id, new_title):
        """Rename a note safely while preserving UUID, body bytes, and incoming links."""
        clean = str(new_title or '').strip()
        if not clean or len(clean) > 80 or any(ord(c) < 32 for c in clean):
            raise VaultError('新标题须为一行，1 到 80 个字符。')
        with self.locked():
            note = self.find(note_id)
            old_path = note['path']
            old_rel = old_path.relative_to(self.root).with_suffix('').as_posix()
            meta = dict(note['meta'])
            meta['title'] = clean
            new_data = write_document(note, meta)
            validate_note(read_note_bytes(new_data, old_path), self.registry)
            atomic_write(old_path, new_data, note['bytes'])
            stem = self._safe_stem(clean)
            target_path = old_path
            if old_path.stem != stem:
                folder = old_path.parent
                for number in range(1, 10001):
                    cand_name = f'{stem}.md' if number == 1 else f'{stem}（{number}）.md'
                    cand = folder / cand_name
                    if cand == old_path:
                        break
                    if not cand.exists():
                        old_path.rename(cand)
                        target_path = cand
                        break
            new_rel = target_path.relative_to(self.root).with_suffix('').as_posix()
            # Update incoming `related` references pointing to old_rel across active notes
            relinked = self._rewrite_incoming_links(note_id, old_rel, new_rel, clean)
            self.relink()
            return {'note_id': note_id, 'title': clean,
                    'old_path': old_rel + '.md', 'path': new_rel + '.md', 'relinked': relinked}

    def _rewrite_incoming_links(self, target_id, old_rel, new_rel, new_title):
        safe_display = new_title.replace('|', '／').replace(']', '）')
        new_link = f'[[{new_rel}|{safe_display}]]'
        updated = 0
        for nid, path in self._index_by_id(('Inbox', 'Notes', 'Sources', 'Archive')).items():
            if nid == target_id:
                continue
            try:
                note = read_note_bytes(self.read_bytes(path), path)
            except VaultError:
                continue
            rel_list = note['meta'].get('related')
            if not isinstance(rel_list, list) or not rel_list:
                continue
            changed = False
            new_list = []
            for item in rel_list:
                m = re.fullmatch(r'\[\[([^\[\]\r\n|]+)(?:\|[^\]\r\n]*)?\]\]', str(item))
                if m and (m.group(1) == old_rel or m.group(1) == target_id or Path(m.group(1)).name == Path(old_rel).name and self.link_target_id(item) == target_id):
                    if new_link not in new_list:
                        new_list.append(new_link)
                    changed = True
                else:
                    if item not in new_list:
                        new_list.append(item)
            if changed:
                meta = dict(note['meta'])
                meta['related'] = new_list
                data = write_document(note, meta)
                atomic_write(path, data, note['bytes'])
                updated += 1
        return updated

    def add_link(self, note_id, target_id, *, relation='related', reason='手动关联'):
        """Manually add a bidirectional-discoverable knowledge link without touching body."""
        check_uuid(note_id)
        check_uuid(target_id)
        if note_id == target_id:
            raise VaultError('不能将笔记关联到自身。')
        if relation not in RELATIONS:
            raise VaultError('不支持的关系类型。')
        with self.locked():
            note = self.find(note_id)
            target = self.find(target_id)
            link_str = self.link_for(target_id)
            meta = dict(note['meta'])
            existing = list(meta.get('related') or [])
            if any(self.link_target_id(x) == target_id for x in existing):
                return {'note_id': note_id, 'target_id': target_id, 'status': 'already_linked', 'link': link_str}
            existing.append(link_str)
            meta['related'] = existing
            new_data = write_document(note, meta)
            validate_note(read_note_bytes(new_data, note['path']), self.registry)
            atomic_write(note['path'], new_data, note['bytes'])
            return {'note_id': note_id, 'target_id': target_id, 'target_title': safe_title(target),
                    'status': 'linked', 'link': link_str, 'relation': relation, 'reason': reason}

    def remove_link(self, note_id, target_id):
        """Manually remove a knowledge link without touching body bytes."""
        check_uuid(note_id)
        check_uuid(target_id)
        with self.locked():
            note = self.find(note_id)
            meta = dict(note['meta'])
            existing = list(meta.get('related') or [])
            kept = [x for x in existing if self.link_target_id(x) != target_id and target_id not in x]
            if len(kept) == len(existing):
                return {'note_id': note_id, 'target_id': target_id, 'status': 'not_linked'}
            meta['related'] = kept
            new_data = write_document(note, meta)
            validate_note(read_note_bytes(new_data, note['path']), self.registry)
            atomic_write(note['path'], new_data, note['bytes'])
            return {'note_id': note_id, 'target_id': target_id, 'status': 'unlinked'}

    def note_links(self, note_id):
        """Return outgoing links and incoming backlinks for a note."""
        note = self.find(note_id, include_archived=True)
        note_rel = note['path'].relative_to(self.root).with_suffix('').as_posix()
        note_stem = note['path'].stem
        outgoing = []
        for ref in note['meta'].get('related') or []:
            tid = self.link_target_id(ref)
            if tid:
                try:
                    t = self.find(tid, include_archived=True)
                    outgoing.append({'note_id': tid, 'title': safe_title(t),
                                     'path': t['path'].relative_to(self.root).as_posix(),
                                     'type': t['meta']['type'], 'domains': t['meta']['domains'],
                                     'archived': bool(t['meta'].get('archived'))})
                except VaultError:
                    pass
        backlinks = []
        for other_id, path in self._index_by_id(('Inbox', 'Notes', 'Sources')).items():
            if other_id == note_id:
                continue
            try:
                other = read_note_bytes(self.read_bytes(path), path)
            except VaultError:
                continue
            hit = False
            for ref in other['meta'].get('related') or []:
                if self.link_target_id(ref) == note_id:
                    hit = True
                    break
            if not hit:
                body_text = other['body'].decode('utf-8', errors='replace')
                if f'[[{note_rel}' in body_text or f'[[{note_stem}]]' in body_text or f'[[{note_stem}|' in body_text or f'[[{note_id}' in body_text:
                    hit = True
            if hit:
                backlinks.append({'note_id': other_id, 'title': safe_title(other),
                                  'path': path.relative_to(self.root).as_posix(),
                                  'type': other['meta']['type'], 'domains': other['meta']['domains']})
        return {'note_id': note_id, 'title': safe_title(note), 'outgoing': outgoing, 'backlinks': backlinks}

    def archive_note(self, note_id):
        """Safely archive a note into Archive/ while keeping UUID, body, and link integrity."""
        with self.locked():
            note = self.find(note_id)
            old_path = note['path']
            old_folder = old_path.parent.relative_to(self.root).as_posix()
            old_rel = old_path.relative_to(self.root).with_suffix('').as_posix()
            meta = dict(note['meta'])
            meta['archived'] = True
            meta['archived_from'] = old_folder
            new_data = write_document(note, meta)
            validate_note(read_note_bytes(new_data, old_path), self.registry)
            archive_dir = self.path('Archive')
            archive_dir.mkdir(exist_ok=True)
            stem = old_path.stem
            dest = archive_dir / old_path.name
            idx = 2
            while dest.exists():
                dest = archive_dir / f'{stem}（{idx}）.md'
                idx += 1
            atomic_write(old_path, new_data, note['bytes'])
            old_path.rename(dest)
            new_rel = dest.relative_to(self.root).with_suffix('').as_posix()
            self._rewrite_incoming_links(note_id, old_rel, new_rel, safe_title(note))
            return {'note_id': note_id, 'archived_from': old_folder, 'path': new_rel + '.md', 'status': 'archived'}

    def unarchive_note(self, note_id):
        """Restore an archived note back to its original folder."""
        with self.locked():
            note = self.find(note_id, include_archived=True)
            old_path = note['path']
            if not old_path.is_relative_to(self.root / 'Archive'):
                raise VaultError('该笔记不在归档箱中。')
            old_rel = old_path.relative_to(self.root).with_suffix('').as_posix()
            restore_folder = note['meta'].get('archived_from') or 'Notes'
            if restore_folder not in ('Inbox', 'Notes', 'Sources'):
                restore_folder = 'Notes'
            meta = dict(note['meta'])
            meta.pop('archived', None)
            meta.pop('archived_from', None)
            new_data = write_document(note, meta)
            validate_note(read_note_bytes(new_data, old_path), self.registry)
            target_dir = self.path(restore_folder)
            target_dir.mkdir(exist_ok=True)
            stem = old_path.stem
            dest = target_dir / old_path.name
            idx = 2
            while dest.exists():
                dest = target_dir / f'{stem}（{idx}）.md'
                idx += 1
            atomic_write(old_path, new_data, note['bytes'])
            old_path.rename(dest)
            new_rel = dest.relative_to(self.root).with_suffix('').as_posix()
            self._rewrite_incoming_links(note_id, old_rel, new_rel, safe_title(note))
            return {'note_id': note_id, 'restored_to': restore_folder, 'path': new_rel + '.md', 'status': 'restored'}

    def list_archived(self):
        items = []
        for nid, path in self._index_by_id(('Archive',)).items():
            try:
                note = read_note_bytes(self.read_bytes(path), path)
            except VaultError:
                continue
            items.append({
                'note_id': nid,
                'title': safe_title(note),
                'type': note['meta'].get('type', 'idea'),
                'domains': list(note['meta'].get('domains') or []),
                'topics': list(note['meta'].get('topics') or []),
                'archived_from': note['meta'].get('archived_from', 'Notes'),
                'path': path.relative_to(self.root).as_posix(),
            })
        return items

    def approve_with_overrides(self, note_id, proposal_id, *, domains=None, topics=None,
                               kind=None, title=None, accepted_links=None):
        """Approve a reviewed proposal with explicit human corrections to classification/topics/links."""
        with self.locked():
            proposal_path = self.path(f'Reviews/{note_id}.json')
            proposal = json.loads(proposal_path.read_text(encoding='utf-8'))
            if not proposal_id or proposal.get('proposal_id') != proposal_id:
                raise VaultError('The proposal changed since it was read; review it again before approving.')
            verify_proposal_identity(proposal)
            note = self.find(note_id)
            if (proposal.get('note_id') != note_id or proposal.get('status') != 'pending'
                    or proposal.get('privacy') != note['meta']['privacy']
                    or proposal.get('input_hash') != sha(note['body'])
                    or proposal.get('source_revision') != sha(note['bytes'])):
                raise VaultError('Stale proposal; original or metadata changed.')
            self.check_vocab(proposal.get('vocab_digest'))
            candidates = self.candidates(note_id)
            allowed = proposal.get('candidate_revisions') or {}
            if any(target not in candidates or sha(candidates[target]['bytes']) != rev for target, rev in allowed.items()):
                raise VaultError('Candidate content changed; proposal requires review.')
            resp = proposal['response']
            final_type = kind if kind is not None else resp['type']
            final_domains = list(dict.fromkeys(domains)) if domains is not None else list(resp['domain_ids'])
            final_topics = list(dict.fromkeys(topics)) if topics is not None else list(resp['approved_topic_ids'])
            if final_type not in TYPES:
                raise VaultError('不支持的笔记类型。')
            if len(final_domains) > 3 or not set(final_domains) <= {d['id'] for d in self.registry['domains']}:
                raise VaultError('领域最多选择 3 个且须为有效领域。')
            if len(final_topics) > 5 or not set(final_topics) <= {t['id'] for t in self.registry['approved_topics']}:
                raise VaultError('主题最多选择 5 个且须为已批准主题。')

            selected_links = []
            if accepted_links is None:
                selected_links = list(resp['links'])
            else:
                for tid in dict.fromkeys(accepted_links):
                    check_uuid(tid)
                    if tid == note_id:
                        raise VaultError('Self-link is not allowed.')
                    self.find(tid)  # verify target exists
                    orig = next((l for l in resp['links'] if l['target_id'] == tid), None)
                    selected_links.append(orig or {'target_id': tid, 'relation': 'related', 'reason': '人工补充关联'})

            meta = dict(note['meta'])
            if title is not None and str(title).strip():
                clean_title = str(title).strip()
                if len(clean_title) > 80:
                    raise VaultError('标题最多 80 个字符。')
                meta['title'] = clean_title
            receipt_id = str(uuid.uuid4())
            meta.update({
                'type': final_type,
                'statement_kind': resp['statement_kind'],
                'domains': final_domains,
                'topics': final_topics,
                'ai_status': 'approved',
                'review_ref': receipt_id,
                'related': [self.link_for(l['target_id']) for l in selected_links],
            })
            new_data = write_document(note, meta)
            validate_note(read_note_bytes(new_data, note['path']), self.registry)
            receipt = {
                'receipt_version': 2,
                'receipt_id': receipt_id,
                'note_id': note_id,
                'proposal_id': proposal['proposal_id'],
                'approved_at': now(),
                'action': 'approve_edited',
                'source_revision': proposal['source_revision'],
                'proposal_snapshot': proposal,
                'status': 'pending',
                'previous_state': {k: note['meta'].get(k, [] if k in ('domains', 'topics', 'related') else None)
                                   for k in APPROVAL_FIELDS - {'review_ref'}},
                'decision': {'type': final_type, 'statement_kind': resp['statement_kind'],
                             'domains': final_domains, 'topics': final_topics,
                             'verification': 'unverified', 'links': selected_links, 'reject_reason': None},
            }
            receipt_path = self.path(f'Receipts/{receipt_id}.json')
            receipt_path.parent.mkdir(exist_ok=True)
            receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            self.apply_transaction(receipt, note, new_data, 'approve')
            proposal['status'] = 'consumed'
            proposal['receipt_id'] = receipt_id
            atomic_write(proposal_path, (json.dumps(proposal, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
            return receipt_id

    def propose(self, note_id, remote=None, allow_private=False):
        with self.locked():
            return self._propose(note_id, remote, allow_private=allow_private)

    def _propose(self, note_id, remote=None, allow_private=False):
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
        if not raw.strip():
            raw = note['meta'].get('title') or note['path'].stem
            if not isinstance(raw, str) or not raw.strip():
                raise VaultError('请先填写标题或正文，再重试建议。')
        candidates = self.candidates(note_id)
        recalled = self.recall(raw, note_id)
        allowed = {target: sha(candidates[target]['bytes']) for target in recalled}
        topics = sorted({topic['id'] for topic in self.registry['approved_topics']
                         if topic.get('status', 'active') != 'deprecated'
                         and any(contains_term(raw, term) for term in [topic['label'], *topic.get('aliases', []), *topic.get('triggers', [])])
                         and not any(cue in raw for cue in topic.get('negative', []))})
        domain_scores = {}
        for topic in self.registry['approved_topics']:
            if topic['id'] in topics:
                for idx, d in enumerate(topic.get('domains') or []):
                    domain_scores[d] = domain_scores.get(d, 0.0) + (1.0 if idx == 0 else 0.7)
        domains = sorted(domain_scores, key=lambda d: (-domain_scores[d], d))[:3]
        kind = 'question' if any(c in raw for c in ('？', '?', '为什么', '如何', '是否', '能否')) else 'idea'
        statement = 'question' if kind == 'question' else ('opinion' if any(c in raw for c in ('我觉得', '我认为')) else 'unspecified')
        title = raw.strip().splitlines()[0][:80]
        response = {'suggested_title': title, 'type': kind, 'statement_kind': statement, 'domain_ids': domains,
                    'approved_topic_ids': topics, 'topic_suggestions': [], 'verification': 'unverified',
                    'links': [{'target_id': target, 'relation': 'related', 'reason': '主题词、别名或文中引用的资料标题匹配，请核对实际语境。'} for target in recalled]}
        validate_response(response, allowed, self.registry)
        model_id = 'local-controlled-rules-v1'
        remote_status = 'not_requested'
        error = None
        if remote is not None:
            # Remote is a second stage: it can only narrow what local rules found.
            from services.remote_gate import RemoteGate, ask_remote, merge_remote
            client, model = remote
            payload, sent_ids = RemoteGate(self).build(note, candidates, recalled,
                                                       allow_private=allow_private)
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
                error = str(exc)[:200]
                response = self._local_response(raw, kind, statement, title, domains, topics, recalled)
                model_id = 'local-controlled-rules-v1'
            except Exception as exc:  # any other shape error is a documented degrade
                remote_status = 'rejected_by_contract'
                error = f'{type(exc).__name__}: {str(exc)[:150]}'
                response = self._local_response(raw, kind, statement, title, domains, topics, recalled)
                model_id = 'local-controlled-rules-v1'
        proposal = self._write_proposal(note_id, note, allowed, response, model_id, remote_status, error)
        return proposal

    @staticmethod
    def _local_response(raw, kind, statement, title, domains, topics, recalled):
        return {'suggested_title': title, 'type': kind, 'statement_kind': statement, 'domain_ids': domains,
                'approved_topic_ids': topics, 'topic_suggestions': [], 'verification': 'unverified',
                'links': [{'target_id': target, 'relation': 'related', 'reason': '主题词、别名或文中引用的资料标题匹配，请核对实际语境。'} for target in recalled]}

    def _write_proposal(self, note_id, note, allowed, response, model_id, remote_status, error=None):
        validate_response(response, allowed, self.registry)
        # F02: the identity is the content. Any substantive change to the advice,
        # model output, vocabulary or candidate context yields a new ID.
        content = {'note_id': note_id, 'source_revision': sha(note['bytes']), 'input_hash': sha(note['body']),
                   'vocab_version': self.registry['vocab_version'], 'vocab_digest': self.vocab_digest(),
                   'privacy': note['meta']['privacy'], 'model_id': model_id, 'remote_status': remote_status,
                   'candidate_revisions': allowed, 'response': response, 'remote_error': error}
        content_hash = json_hash(content)
        proposal = {'envelope_version': 2, 'proposal_id': str(uuid.uuid5(uuid.NAMESPACE_URL, 'kos-proposal:' + content_hash)),
                    'content_hash': content_hash, 'note_id': note_id,
                    'input_hash': content['input_hash'], 'source_revision': content['source_revision'],
                    'vocab_version': content['vocab_version'], 'vocab_digest': content['vocab_digest'],
                    'privacy': content['privacy'], 'model_id': model_id,
                    'generated_at': now(), 'candidate_revisions': allowed, 'response': response, 'status': 'pending',
                    'remote_status': remote_status, 'immutable': True}
        if error:
            proposal['remote_error'] = error
        target = self.path(f'Reviews/{note_id}.json')
        target.parent.mkdir(exist_ok=True)
        if target.exists():
            try:
                previous = json.loads(target.read_text(encoding='utf-8'))
            except ValueError:
                previous = {}
            if previous.get('status') == 'consumed' and self.find(note_id)['meta'].get('review_ref'):
                raise VaultError('Proposal was already consumed; the note is published.')
            if previous.get('content_hash') == content_hash:
                proposal['proposal_id'] = previous['proposal_id']
                proposal['generated_at'] = previous.get('generated_at', proposal['generated_at'])
                # Identical content keeps its ID (F02), but the review always reopens
                # as pending: a consumed proposal whose note is no longer published
                # (e.g. after a revoke) must be reviewable again.
                proposal['status'] = 'pending'
        atomic_write(target, (json.dumps(proposal, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        atomic_write(self.path(f'Reviews/{note_id}.md'), self.review_markdown(note_id).encode('utf-8'))
        return proposal

    def vocab_digest(self):
        return self.vocab_digest_of(self.registry)

    @staticmethod
    def vocab_digest_of(registry):
        return sha(json.dumps({'domains': registry['domains'], 'topics': registry['approved_topics']},
                              ensure_ascii=False, sort_keys=True).encode('utf-8'))

    def vocab_digests(self):
        """Digest of BOTH the cached registry and the on-disk vocabulary (R5)."""
        disk = json.loads(self.safe_read(self.path('System/taxonomy.json')))
        return {'cached': self.vocab_digest_of(self.registry), 'disk': self.vocab_digest_of(disk)}

    def check_vocab(self, expected_digest):
        """Same version number is not enough: content must still match (R5)."""
        digs = self.vocab_digests()
        if expected_digest != digs['cached'] or expected_digest != digs['disk']:
            raise VaultError('Vocabulary content changed since the proposal; review it again.')

    def link_for(self, target_id):
        """Render a wikilink using the target's CURRENT vault path (R4).

        Obsidian resolves links by path/name, not by the in-file id, so we must
        emit the real path; the UUID identity stays in the receipt.
        """
        target = self.find(target_id)
        rel = target['path'].relative_to(self.root).with_suffix('').as_posix()
        title = safe_title(target).replace('|', '／').replace(']', '）')
        return f'[[{rel}|{title}]]'

    def resolve_link(self, link):
        m = re.fullmatch(r'\[\[([^\[\]\r\n|]+)(?:\|[^\]\r\n]*)?\]\]', str(link))
        if not m:
            raise VaultError('Malformed link.')
        target = m.group(1)
        try:
            check_uuid(target)
            return self.find(target)['path'].resolve()
        except VaultError:
            pass
        direct = self.root / (target + '.md')
        if direct.exists():
            return direct.resolve()
        name = Path(target).name
        for directory in ('Notes', 'Sources', 'Inbox', 'Archive'):
            candidate = self.root / directory / (name + '.md')
            if candidate.exists():
                return candidate.resolve()
        raise VaultError('Link target does not resolve to a file in the vault.')

    def relink(self):
        """Rebuild published links from the receipt's immutable target ids (R4/C04).

        This is a *derived* operation: it only rewrites `related`, keeps the
        human's other edits, and never touches the approval baseline
        (`applied_revision`) or `written_state`.
        """
        updated = 0
        for note_id, path in self._index_by_id().items():
            note = read_note_bytes(self.read_bytes(path), path)
            validate_note(note, self.registry)
            rid = note['meta'].get('review_ref')
            if not rid:
                continue
            receipt_path = self.path(f'Receipts/{rid}.json')
            if not receipt_path.exists():
                continue
            receipt = json.loads(self.safe_read(receipt_path))
            if receipt.get('action') == 'revoke' or receipt.get('status') in TERMINAL_RECEIPT_STATES:
                continue
            links = [self.link_for(l['target_id']) for l in receipt.get('decision', {}).get('links', [])]
            if note['meta'].get('related') == links:
                continue
            meta = dict(note['meta'])
            meta['related'] = links
            data = write_document(note, meta)
            validate_note(read_note_bytes(data, note['path']), self.registry)
            journal = Journal(self, rid, note, data, 'relink')
            journal_path = self.journal_dir() / journal.path_name
            write_journal(journal_path, journal)
            self._apply_relink_bytes({**journal.data, 'original': note['bytes'], 'new': data},
                                     receipt, receipt_path)
            if journal_path.exists():
                journal_path.unlink()
            updated += 1
        return {'updated': updated}

    def _apply_relink_bytes(self, journal, receipt, receipt_path):
        """Write a relink journal's bytes and record derived history only (C04)."""
        note_path = self._journal_note_path(journal)
        current = self.read_bytes(note_path) if note_path.exists() else None
        if current is None or sha(current) != journal['original_sha']:
            raise VaultError('Note changed since the relink was prepared; relink aborted.')
        atomic_write(note_path, journal['new'], journal['original'])
        receipt.setdefault('relink_history', []).append(
            {'at': now(), 'from_sha': journal['original_sha'], 'to_sha': journal['new_sha']})
        receipt['derived_revision'] = journal['new_sha']
        atomic_write(receipt_path, (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        return True

    def defer(self, note_id, proposal_id):
        """W05 '稍后': keep the proposal, change nothing on the note."""
        with self.locked():
            path = self.path(f'Reviews/{note_id}.json')
            proposal = json.loads(path.read_text(encoding='utf-8'))
            if proposal.get('status') != 'pending' or proposal.get('proposal_id') != proposal_id:
                raise VaultError('Only the current pending proposal can be deferred.')
            proposal['status'] = 'deferred'
            atomic_write(path, (json.dumps(proposal, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
            atomic_write(self.path(f'Reviews/{note_id}.md'), self.review_markdown(note_id).encode('utf-8'))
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
            proposal['generated_at'] = now()
            atomic_write(path, (json.dumps(proposal, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
            atomic_write(self.path(f'Reviews/{note_id}.md'), self.review_markdown(note_id).encode('utf-8'))
            return {'status': 'pending', 'proposal_id': proposal['proposal_id']}

    def _assert_revoke_safe(self, note, original_receipt):
        """Refuse a revoke that would overwrite fields the human changed (C04)."""
        written = original_receipt.get('written_state')
        if not written:
            decision = original_receipt.get('decision') or {}
            written = {'type': decision.get('type'),
                       'statement_kind': decision.get('statement_kind', 'unspecified'),
                       'domains': sorted(decision.get('domains') or []),
                       'topics': sorted(decision.get('topics') or []),
                       'related_targets': sorted(str(l.get('target_id')) for l in decision.get('links') or [])}
        current = {'type': note['meta']['type'],
                   'statement_kind': note['meta'].get('statement_kind', 'unspecified'),
                   'domains': sorted(note['meta']['domains']),
                   'topics': sorted(note['meta']['topics'])}
        conflicts = [k for k, v in current.items() if written.get(k) != v]
        # Links may legitimately be re-rendered by relink, so compare by target id.
        written_targets = sorted(str(x) for x in (written.get('related_targets') or []))
        current_targets = sorted(str(self.link_target_id(l) or l) for l in note['meta'].get('related', []))
        if written_targets != current_targets:
            conflicts.append('related')
        if conflicts:
            raise VaultError('The note was changed after approval in: ' + ', '.join(sorted(conflicts))
                             + '. Revoke would reset later edits; handle the conflict explicitly.')

    def reject(self, note_id, reason, proposal_id=None):
        """Reject the whole suggestion: publish NOTHING, keep the note pending.

        This is deliberately not `approve(reject_reason=...)`: that path still
        publishes the classification and only drops the links. A full rejection
        must leave the note exactly as the human wrote it, with an auditable
        receipt recording why.
        """
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 160:
            raise VaultError('Rejection requires a reason of 1-160 characters.')
        with self.locked():
            proposal_path = self.path(f'Reviews/{note_id}.json')
            if not proposal_path.exists():
                raise VaultError('No proposal to reject.')
            proposal = json.loads(proposal_path.read_text(encoding='utf-8'))
            if proposal_id is not None and proposal.get('proposal_id') != proposal_id:
                raise VaultError('The proposal changed since it was read; review it again before rejecting.')
            verify_proposal_identity(proposal)
            note = self.find(note_id)
            if (proposal.get('note_id') != note_id or proposal.get('status') != 'pending'
                    or proposal.get('input_hash') != sha(note['body'])
                    or proposal.get('source_revision') != sha(note['bytes'])):
                raise VaultError('Stale proposal; original or metadata changed.')
            receipt = {'receipt_version': 2, 'receipt_id': str(uuid.uuid4()), 'note_id': note_id,
                       'proposal_id': proposal['proposal_id'], 'approved_at': now(),
                       'action': 'reject', 'source_revision': proposal['source_revision'],
                       'proposal_snapshot': proposal, 'status': 'applied',
                       'applied_revision': sha(note['bytes']),
                       'previous_state': {k: note['meta'].get(
                           k, [] if k in ('domains', 'topics', 'related') else None)
                           for k in APPROVAL_FIELDS - {'review_ref'}},
                       'decision': {'type': proposal['response']['type'],
                                    'statement_kind': proposal['response']['statement_kind'],
                                    'domains': [], 'topics': [], 'verification': 'unverified',
                                    'links': [], 'reject_reason': reason}}
            receipt_path = self.path(f'Receipts/{receipt["receipt_id"]}.json')
            receipt_path.parent.mkdir(exist_ok=True)
            atomic_write(receipt_path,
                         (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
            proposal['status'] = 'rejected'
            proposal['receipt_id'] = receipt['receipt_id']
            proposal['reject_reason'] = reason
            atomic_write(proposal_path,
                         (json.dumps(proposal, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
            return receipt['receipt_id']

    def revoke(self, note_id, reason):
        """W05 '撤销': append a new pending event; apply it through the same
        transaction path as approval. History is never rewritten (F03)."""
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 160:
            raise VaultError('Revocation requires a reason of 1-160 characters.')
        with self.locked():
            note = self.find(note_id)
            original_id = note['meta'].get('review_ref')
            if not original_id:
                raise VaultError('Nothing to revoke: the note has no applied receipt.')
            original = json.loads(self.path(f'Receipts/{original_id}.json').read_text(encoding='utf-8'))
            if original.get('status') != 'applied':
                raise VaultError('Only an applied receipt can be revoked.')
            # C04: only revert what THIS approval wrote. If the human changed a
            # managed field afterwards, keep their value and refuse explicitly.
            self._assert_revoke_safe(note, original)
            previous = original.get('previous_state') or {}
            decision = {'type': previous.get('type') or 'idea', 'statement_kind': previous.get('statement_kind') or 'unspecified',
                        'domains': list(previous.get('domains') or []), 'topics': list(previous.get('topics') or []),
                        'verification': 'unverified', 'links': [], 'reject_reason': reason}
            receipt = {'receipt_version': 2, 'receipt_id': str(uuid.uuid4()), 'note_id': note_id,
                       'proposal_id': original.get('proposal_id'), 'approved_at': now(), 'action': 'revoke',
                       'revokes': original_id, 'source_revision': sha(note['bytes']),
                       'proposal_snapshot': original.get('proposal_snapshot'), 'status': 'pending',
                       'previous_state': {k: note['meta'].get(k, [] if k in ('domains', 'topics', 'related') else None) for k in APPROVAL_FIELDS - {'review_ref'}},
                       'decision': decision}
            receipt_path = self.path(f'Receipts/{receipt["receipt_id"]}.json')
            receipt_path.parent.mkdir(exist_ok=True)
            atomic_write(receipt_path, (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
            self.apply_receipt(receipt['receipt_id'], expected_status='pending')
            return receipt['receipt_id']

    def _approve(self, note_id, accepted=None, reject_reason=None, proposal_id=None):
        proposal_path = self.path(f'Reviews/{note_id}.json')
        proposal = json.loads(proposal_path.read_text(encoding='utf-8'))
        if proposal_id is not None and proposal.get('proposal_id') != proposal_id:
            raise VaultError('The proposal changed since it was read; review it again before approving.')
        # F02: the approved ID must still match the content it was derived from.
        verify_proposal_identity(proposal)
        note = self.find(note_id)
        if (proposal.get('note_id') != note_id or proposal.get('status') != 'pending'
                or proposal.get('privacy') != note['meta']['privacy']
                or proposal.get('input_hash') != sha(note['body']) or proposal.get('source_revision') != sha(note['bytes'])):
            raise VaultError('Stale proposal; original or metadata changed.')
        if proposal.get('vocab_version') != self.registry['vocab_version']:
            raise VaultError('Vocabulary changed; proposal requires review.')
        # R5: re-check the vocabulary CONTENT, not just its version number.
        self.check_vocab(proposal.get('vocab_digest'))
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

    def journal_dir(self):
        return self.path('System/journal')

    def journal_archive_dir(self):
        return self.path('System/journal/archive')

    def conflict_root(self):
        return self.path('System/conflicts')

    def active_journal_files(self):
        """Only files directly inside the journal directory; archives live below (C03)."""
        folder = self.journal_dir()
        return sorted(folder.glob('*.json')) if folder.exists() else []

    def apply_transaction(self, receipt, note, new_data, action):
        """Journal -> write note -> mark receipt -> drop journal (R1/R2).

        Every boundary is recoverable: the journal holds both the original and
        the intended bytes, so recovery never needs to parse the note.
        """
        rid = receipt['receipt_id']
        journal = Journal(self, rid, note, new_data, action)
        journal_path = self.journal_dir() / journal.path_name
        write_journal(journal_path, journal)
        atomic_write(note['path'], new_data, note['bytes'])
        receipt['status'] = 'applied'
        receipt['applied_revision'] = sha(new_data)
        receipt['written_state'] = self.approval_state(
            note, new_data, [l['target_id'] for l in (receipt.get('decision') or {}).get('links') or []])
        atomic_write(self.path(f'Receipts/{rid}.json'),
                     (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        if journal_path.exists():
            journal_path.unlink()
        return True

    @staticmethod
    def approval_state(note, data, target_ids=()):
        """The approval-managed fields as written, used later to scope a revoke (C04)."""
        written = read_note_bytes(data, note['path'])
        return {'type': written['meta']['type'],
                'statement_kind': written['meta'].get('statement_kind', 'unspecified'),
                'domains': sorted(written['meta']['domains']),
                'topics': sorted(written['meta']['topics']),
                'related_targets': sorted(str(t) for t in target_ids)}

    def link_target_id(self, link):
        """Resolve a published link back to its stable target id (path churn tolerant)."""
        try:
            path = self.resolve_link(link)
        except VaultError:
            return None
        note = read_note_bytes(self.read_bytes(path), path)
        return note['meta'].get('id')

    def _journal_note_path(self, journal):
        """Boundary-checked path for a journal target (hardening section 5)."""
        path = self.path(journal['note_relpath'])
        if not path.is_relative_to(self.root):
            raise VaultError('Journal path escapes the vault.')
        return path

    def _read_receipt_for_journal(self, journal):
        receipt_path = self.path(f"Receipts/{journal['receipt_id']}.json")
        if not receipt_path.exists():
            raise VaultError('Receipt for this journal is missing.')
        try:
            receipt = json.loads(self.safe_read(receipt_path))
        except (OSError, ValueError):
            raise VaultError('Receipt for this journal is unreadable.') from None
        if not isinstance(receipt, dict) or receipt.get('receipt_id') != journal['receipt_id']:
            raise VaultError('Receipt identity does not match the journal.')
        if receipt.get('note_id') != journal['note_id']:
            raise VaultError('Receipt note_id does not match the journal.')
        return receipt, receipt_path

    def _archive_journal(self, journal_path):
        archive = self.journal_archive_dir()
        archive.mkdir(parents=True, exist_ok=True)
        target = archive / journal_path.name
        if target.exists():
            target = archive / f'{journal_path.stem}.{uuid.uuid4().hex[:8]}.json'
        journal_path.replace(target)
        return target

    def write_conflict_bundle(self, journal, journal_path, current, reason):
        """Preserve every observed version, additively (C01/D01/D03).

        Versions are stored as `versions/<sha256>.bin`, so re-running recovery can
        only ever ADD a version, never overwrite one. `meta.json` is written last
        and carries an append-only observation list; its presence means the bundle
        is complete, so the event state may then be updated.
        """
        entry = self.conflict_root() / journal['journal_id']
        versions = entry / 'versions'
        versions.mkdir(parents=True, exist_ok=True)

        observations = []
        try:
            previous = json.loads((entry / 'meta.json').read_text(encoding='utf-8'))
            observations = list(previous.get('observations') or [])
        except (OSError, ValueError):
            observations = []

        def observe(role, data, existed=True):
            digest = sha(data)
            # store_version_blob verifies existing copies and stages+verifies new
            # ones, so a torn write can never be declared complete (E01).
            blob, how = store_version_blob(entry, data)
            if not any(o['sha'] == digest and o['role'] == role for o in observations):
                observations.append({'role': role, 'sha': digest, 'bytes': len(data),
                                     'file': blob.relative_to(entry).as_posix(),
                                     'existed': existed, 'stored': how, 'at': now()})

        observe('original', journal['original'])
        observe('intended', journal['new'])
        if current is not None:
            observe('current', current)
        else:
            observe('absent', b'', existed=False)

        # Nothing may be declared complete until every referenced copy verifies.
        bad = verify_bundle_observations(entry, observations)
        if bad:
            raise BundleIncomplete('Conflict bundle is incomplete; unverified roles: ' + ', '.join(sorted(bad)))

        meta = {'journal_id': journal['journal_id'], 'receipt_id': journal['receipt_id'],
                'note_id': journal['note_id'], 'note_relpath': journal['note_relpath'],
                'action': journal['action'], 'reason': reason,
                'original_sha': journal['original_sha'], 'new_sha': journal['new_sha'],
                'current_sha': sha(current) if current is not None else None,
                'current_existed': current is not None,
                'observations': observations, 'updated_at': now()}
        try:
            atomic_write(entry / 'meta.json', (json.dumps(meta, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        except OSError as exc:
            raise BundleIncomplete(f'Conflict manifest could not be written: {exc}') from None
        return entry

    def pending_observation_path(self, entry):
        return Path(entry) / 'pending-observation.json'

    def mark_pending_observation(self, entry, meta, latest, reason):
        """Durable work item so a failed save of the newest version can be retried (E01-R).

        The conflict may already be archived, so recovery needs its own durable
        pointer; otherwise the newest version would have no independent copy and
        no way to obtain one.
        """
        record = {'journal_id': meta.get('journal_id'), 'receipt_id': meta.get('receipt_id'),
                  'note_id': meta.get('note_id'), 'note_relpath': meta['note_relpath'],
                  'expected_sha': sha(latest) if latest is not None else None,
                  'expected_bytes': len(latest) if latest is not None else None,
                  'reason': reason, 'attempts': 1, 'created_at': now(), 'updated_at': now()}
        try:
            previous = json.loads(self.pending_observation_path(entry).read_text(encoding='utf-8'))
            record['attempts'] = int(previous.get('attempts') or 0) + 1
            record['created_at'] = previous.get('created_at') or record['created_at']
        except (OSError, ValueError):
            pass
        try:
            atomic_write(self.pending_observation_path(entry),
                         (json.dumps(record, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        except OSError as exc:
            raise BundleIncomplete(f'The pending-observation marker could not be written: {exc}') from None
        return record

    def reobserve_pending(self, entry):
        """Re-read the note, persist the newest version, then rebind the manifest."""
        entry = Path(entry)
        marker_path = self.pending_observation_path(entry)
        marker = json.loads(marker_path.read_text(encoding='utf-8'))
        note_path = self.path(marker['note_relpath'])
        if not note_path.exists():
            raise BundleIncomplete('The note no longer exists; the pending version cannot be observed.')
        latest = self.read_bytes(note_path)
        meta_path = entry / 'meta.json'
        if not meta_path.exists():
            raise BundleIncomplete('The conflict manifest is missing; the pending version cannot be bound.')
        meta = json.loads(meta_path.read_text(encoding='utf-8'))
        # Verified write + manifest update; raises BundleIncomplete on failure, leaving
        # the marker in place so the work item stays open and retryable.
        self._observe_extra(entry, meta_path, meta, latest)
        superseded = marker.get('expected_sha') not in (None, sha(latest))
        try:
            marker_path.unlink()
        except OSError as exc:
            raise BundleIncomplete(f'The pending marker could not be cleared: {exc}') from None
        return {'observed_sha': sha(latest), 'observed_bytes': len(latest),
                'expected_sha': marker.get('expected_sha'),
                'expected_was_superseded': superseded,
                'attempts': marker.get('attempts', 1)}

    def resolve_conflict(self, journal_id, choice, expected_sha=None):
        """Explicit, human-chosen repair of a conflict bundle (D01/D02).

        There is no heuristic here: the caller names the version to restore, the
        write is bound to the bytes just read, and a newer edit aborts it.

        `expected_sha` is the digest of the version the human actually looked at
        (P0-5). Without it, or if it no longer matches the recorded current
        version, the repair is refused so a decision can never be applied to
        content nobody reviewed.
        """
        check_uuid(journal_id)
        entry = self.conflict_root() / journal_id
        meta_path = entry / 'meta.json'
        if not meta_path.exists():
            raise VaultError('No conflict bundle for that journal.')
        # A pending observation must be flushed first, otherwise the binding below
        # is stale and the repair can never proceed (E01-R).
        if self.pending_observation_path(entry).exists():
            self.reobserve_pending(entry)
        meta = json.loads(meta_path.read_text(encoding='utf-8'))
        allowed = {'original': 'original', 'intended': 'intended', 'current': 'current'}
        if choice not in allowed:
            raise VaultError(f'Choice must be one of {sorted(allowed)}.')
        # P0-5: the decision must name the version the human actually reviewed.
        if not expected_sha:
            raise VaultError('冲突裁决必须带上一份你亲自看过的版本摘要（expected_sha）。')
        if expected_sha != meta.get('current_sha'):
            raise VaultError('你看到的版本已经变了；请重新阅读当前内容再裁决，'
                             '不能把旧判断用到新内容上。')
        role = allowed[choice]
        matches = [o for o in meta.get('observations') or [] if o['role'] == role]
        if not matches:
            raise VaultError(f'The bundle holds no "{role}" version to restore.')
        chosen = matches[-1]
        blob = entry / chosen['file']
        if not blob.exists():
            raise VaultError('The recorded version file is missing from the bundle.')
        data = blob.read_bytes()
        if sha(data) != chosen['sha']:
            raise VaultError('The recorded version file does not match its digest.')

        note_path = self.path(meta['note_relpath'])
        current = note_path.read_bytes() if note_path.exists() else None
        if current is None or sha(current) != meta.get('current_sha'):
            raise VaultError('The note changed since the conflict was recorded; '
                             'review it again and resolve the newer conflict.')
        try:
            # Bound to the exact bytes just read: a further save in the write
            # window wins and aborts this repair (D02).
            atomic_write(note_path, data, expected=current)
        except VaultError:
            latest = note_path.read_bytes() if note_path.exists() else None
            # Record the work item BEFORE trying to store the copy: the conflict is
            # already archived, so a durable pointer is the only way to retry (E01-R).
            self.mark_pending_observation(entry, meta, latest,
                                          'repair aborted by a newer editor save')
            try:
                self._observe_extra(entry, meta_path, meta, latest)
                pending = self.pending_observation_path(entry)
                if pending.exists():
                    pending.unlink()
                raise VaultError('The note was edited again during repair; the newest version '
                                 'was kept and preserved in the conflict bundle.') from None
            except BundleIncomplete as exc:
                raise VaultError('The note was edited again during repair and the newest version '
                                 f'could not be saved yet ({exc}). It stays on disk and is queued '
                                 'for the next recovery; run recovery to finish preserving it.') from None

        record = {'journal_id': journal_id, 'choice': role, 'restored_sha': chosen['sha'],
                  'replaced_sha': sha(current), 'at': now()}
        applied = list(meta.get('resolutions') or [])
        applied.append(record)
        meta['resolutions'] = applied
        meta['updated_at'] = now()
        atomic_write(meta_path, (json.dumps(meta, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        self._mark_receipt_resolved(meta.get('receipt_id'), role)
        return record

    def _observe_extra(self, entry, meta_path, meta, latest):
        """Record a version seen while repairing, additively and verified (D02/D03/E01)."""
        if latest is None:
            return
        digest = sha(latest)
        # Same integrity rule as write_conflict_bundle: verified copy or nothing.
        blob, how = store_version_blob(entry, latest)
        observations = list(meta.get('observations') or [])
        if not any(o['sha'] == digest for o in observations):
            observations.append({'role': 'current', 'sha': digest, 'bytes': len(latest),
                                 'file': blob.relative_to(entry).as_posix(),
                                 'existed': True, 'stored': how, 'at': now()})
        bad = verify_bundle_observations(entry, observations)
        if bad:
            raise BundleIncomplete('Conflict bundle is incomplete; unverified roles: ' + ', '.join(sorted(bad)))
        meta['observations'] = observations
        meta['current_sha'] = digest
        meta['updated_at'] = now()
        try:
            atomic_write(meta_path, (json.dumps(meta, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        except OSError as exc:
            raise BundleIncomplete(f'Conflict manifest could not be updated: {exc}') from None

    def _mark_receipt_resolved(self, receipt_id, role):
        if not receipt_id:
            return
        receipt_path = self.path(f'Receipts/{receipt_id}.json')
        if not receipt_path.exists():
            return
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        receipt.setdefault('conflict_resolutions', []).append({'role': role, 'at': now()})
        atomic_write(receipt_path, (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))

    def recover_journals(self):
        """Resolve interrupted note transactions without parsing the note (C01-C03).

        Classification of the bytes currently on disk:
          == intended   -> the write landed; only bookkeeping is missing
          == original   -> never landed; must pass the FULL approval gate again
          anything else -> CONFLICT: preserved, never overwritten (D01)

        There is deliberately no "looks like a half write" heuristic: an empty
        file or a byte prefix of the intended version is just as likely to be a
        human edit, so it is treated as an unknown version and preserved.
        """
        report = {'completed': 0, 'reapplied': 0, 'recovered_from_journal': 0,
                  'conflicts': 0, 'quarantined': [], 'skipped_terminal': 0,
                  'incomplete': [], 'reobserved': 0, 'blocked_receipts': []}
        for journal_path in self.active_journal_files():
            try:
                journal = Journal.load(journal_path)
                note_path = self._journal_note_path(journal)
                receipt, receipt_path = self._read_receipt_for_journal(journal)
            except VaultError as exc:
                # An unverifiable journal must also stop its receipt from being
                # published through the legacy receipt loop (C02/hardening).
                blocked = self._lenient_receipt_id(journal_path)
                if blocked:
                    report['blocked_receipts'].append(blocked)
                report['quarantined'].append({'file': journal_path.name, 'reason': str(exc)[:160]})
                continue
            try:
                self._resolve_journal(journal, journal_path, note_path, receipt, receipt_path, report)
            except (VaultError, OSError) as exc:
                report['quarantined'].append({'file': journal_path.name, 'reason': f'{type(exc).__name__}: {str(exc)[:120]}'})
        # Queued version copies from a failed manual repair (E01-R).
        report['reobserved'] += self._reobserve_pending_items(report)
        return report

    def _reobserve_pending_items(self, report):
        """Finish version copies that a failed repair could not persist (E01-R)."""
        root = self.conflict_root()
        if not root.exists():
            return 0
        done = 0
        for marker in sorted(root.glob('*/pending-observation.json')):
            try:
                self.reobserve_pending(marker.parent)
                done += 1
            except (VaultError, OSError) as exc:
                report['incomplete'].append({'journal': marker.parent.name,
                                             'reason': f'pending observation: {str(exc)[:120]}'})
        return done

    @staticmethod
    def _lenient_receipt_id(journal_path):
        """Best-effort receipt_id from a journal that failed validation."""
        try:
            obj = json.loads(Path(journal_path).read_text(encoding='utf-8'))
            rid = obj.get('receipt_id')
            check_uuid(rid)
            return rid
        except (OSError, ValueError, AttributeError, VaultError):
            return None

    def _resolve_journal(self, journal, journal_path, note_path, receipt, receipt_path, report):
        state = receipt.get('status')
        raw = self.read_bytes(note_path) if note_path.exists() else None
        raw_sha = sha(raw) if raw is not None else None

        # A receipt that is finished business must never be replayed (C03).
        # A conflict, however, keeps absorbing newer versions so that nothing a
        # human saves after the first conflict is ever lost (D03).
        if state in TERMINAL_RECEIPT_STATES:
            if state == 'conflict' and (self.conflict_root() / journal['journal_id'] / 'meta.json').exists():
                try:
                    self.write_conflict_bundle(journal, journal_path, raw,
                                               'additional version observed after the conflict was recorded')
                    self._archive_journal(journal_path)
                except (BundleIncomplete, OSError) as exc:
                    report['incomplete'].append({'journal': journal['journal_id'], 'reason': str(exc)[:160]})
                    return          # keep it retryable; do not archive
                report['skipped_terminal'] += 1
                return
            self._archive_journal(journal_path)
            report['skipped_terminal'] += 1
            return

        if raw is not None and raw_sha == journal['new_sha']:
            # Already effective: only the bookkeeping may be missing.
            if journal['action'] != 'relink' and state != 'applied':
                self._mark_receipt_applied(receipt_path, journal)
            self._archive_journal(journal_path)
            report['completed'] += 1
            return

        if raw is not None and raw_sha == journal['original_sha']:
            # Never effective: it must pass the same gate as a normal approval (C02).
            self._republish_through_gate(journal, receipt, receipt_path, journal_path, report)
            return

        # Anything else is an UNKNOWN version: empty files and byte prefixes
        # included. A byte shape cannot prove who wrote it, so nothing is
        # overwritten and every version is preserved for an explicit choice (D01).
        try:
            entry = self.write_conflict_bundle(
                journal, journal_path, raw,
                'current bytes match neither the original nor the intended version; '
                'no automatic repair is allowed')
        except BundleIncomplete as exc:
            # The copies are not verifiably saved: do NOT finalise, do NOT archive.
            report['incomplete'].append({'journal': journal['journal_id'], 'reason': str(exc)[:160]})
            return
        try:
            self._mark_receipt_terminal(receipt_path, 'conflict',
                                        'current note version is unknown; nothing overwritten', entry)
            self._archive_journal(journal_path)
        except OSError as exc:
            # The bundle is safe but the event could not be finalised: retry later.
            report['incomplete'].append({'journal': journal['journal_id'],
                                         'reason': f'finalise failed: {exc}'[:160]})
            return
        report['conflicts'] += 1

    def _republish_through_gate(self, journal, receipt, receipt_path, journal_path, report):
        """Replay a not-yet-effective transaction only if it still passes every gate."""
        if journal['action'] == 'relink':
            try:
                self._apply_relink_bytes(journal, receipt, receipt_path)
                self._archive_journal(journal_path)
                report['reapplied'] += 1
            except VaultError as exc:
                self._mark_receipt_stale(receipt_path, f'relink no longer valid: {exc}')
                self._archive_journal(journal_path)
                report['skipped_terminal'] += 1
            return
        if receipt.get('status') != 'pending':
            self._mark_receipt_stale(receipt_path, 'receipt not pending; replay refused')
            self._archive_journal(journal_path)
            report['skipped_terminal'] += 1
            return
        try:
            # Delegates to the single approval gate: privacy, source revision,
            # vocabulary digest, candidate existence+revision, event state.
            self.apply_receipt(journal['receipt_id'], expected_status='pending')
        except VaultError as exc:
            self._mark_receipt_stale(receipt_path, f'gate refused replay: {str(exc)[:120]}')
            self._archive_journal(journal_path)
            report['skipped_terminal'] += 1
            return
        written = self.read_bytes(self._journal_note_path(journal))
        if sha(written) != journal['new_sha']:
            self._mark_receipt_stale(receipt_path, 'replay produced unexpected bytes')
            self._archive_journal(journal_path)
            report['skipped_terminal'] += 1
            return
        self._archive_journal(journal_path)
        report['reapplied'] += 1

    def _mark_receipt_terminal(self, receipt_path, status, reason, entry=None):
        if not receipt_path.exists():
            return
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        receipt['status'] = status
        receipt['stale_reason'] = reason
        if entry is not None:
            receipt['conflict_dir'] = entry.relative_to(self.root).as_posix()
        atomic_write(receipt_path, (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))

    def _mark_receipt_applied(self, receipt_path, journal):
        if not receipt_path.exists():
            return
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        if receipt.get('status') == 'applied':
            return
        receipt['status'] = 'applied'
        receipt['applied_revision'] = journal['new_sha']
        atomic_write(receipt_path, (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))

    def _mark_receipt_stale(self, receipt_path, reason):
        if not receipt_path.exists():
            return
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        receipt['status'] = 'stale'
        receipt['stale_reason'] = reason
        atomic_write(receipt_path, (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))

    def apply_receipt(self, receipt_id, expected_status=None):
        check_uuid(receipt_id)
        receipt = json.loads(self.path(f'Receipts/{receipt_id}.json').read_text(encoding='utf-8'))
        note = self.find(receipt['note_id'])
        decision = receipt['decision']
        meta = dict(note['meta'])
        if meta.get('review_ref') == receipt_id and receipt.get('status') == 'applied':
            return False
        if meta.get('review_ref') == receipt_id and receipt.get('status') == 'pending' and receipt.get('action') != 'revoke':
            # Crash between apply and mark: verify bytes still match what we wrote, then mark.
            if receipt.get('applied_revision') and sha(note['bytes']) != receipt['applied_revision']:
                raise VaultError('Receipt is pending but the note no longer matches the applied revision.')
            receipt['status'] = 'applied'
            receipt.setdefault('applied_revision', sha(note['bytes']))
            atomic_write(self.path(f'Receipts/{receipt_id}.json'), (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
            return True
        if expected_status is not None and receipt.get('status') != expected_status:
            raise VaultError('Receipt is not in the required state.')
        if receipt.get('status') not in ('pending', 'applied'):
            raise VaultError('Superseded or unknown receipt cannot be applied.')
        if receipt.get('action') == 'revoke':
            # F03: a revoke is its own event with its own guards. The note must still
            # carry exactly the approval being revoked and match the bytes the
            # revoke was created against.
            if receipt.get('revokes'):
                if note['meta'].get('review_ref') != receipt['revokes']:
                    raise VaultError('The approval being revoked is no longer the current one.')
            if sha(note['bytes']) != receipt['source_revision']:
                raise VaultError('Source changed since the revoke was created; it is not applied.')
            meta.update({'type': decision['type'], 'statement_kind': decision['statement_kind'],
                         'domains': decision['domains'], 'topics': decision['topics'], 'related': [],
                         'ai_status': 'pending'})
            meta.pop('review_ref', None)
            data = write_document(note, meta)
            validate_note(read_note_bytes(data, note['path']), self.registry)
            return self.apply_transaction(receipt, note, data, 'revoke')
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
        # R5: applied recovery must also see the current vocabulary content.
        self.check_vocab(proposal.get('vocab_digest'))
        validate_response(proposal.get('response'), allowed, self.registry)
        for target, revision in allowed.items():
            if target not in {item['meta']['id'] for item in self.candidates(receipt['note_id']).values()}:
                raise VaultError('Candidate missing; receipt not applied.')
            if sha(self.find(target)['bytes']) != revision:
                raise VaultError('Candidate changed; receipt not applied.')
        meta.update({'type': decision['type'], 'statement_kind': decision['statement_kind'],
                     'domains': decision['domains'], 'topics': decision['topics'], 'ai_status': 'approved',
                     'review_ref': receipt_id,
                     'related': [self.link_for(link['target_id']) for link in decision['links']]})
        data = write_document(note, meta)
        validate_note(read_note_bytes(data, note['path']), self.registry)
        return self.apply_transaction(receipt, note, data, 'approve')

    def review_markdown(self, note_id):
        proposal = self.read_json(self.path(f'Reviews/{note_id}.json'))
        response = proposal['response']
        domains = ', '.join(plain_text(d, 8) for d in response['domain_ids']) or '（空，允许弃权）'
        topics = ', '.join(plain_text(t, 8) for t in response['approved_topic_ids']) or '（无已批准主题）'
        lines = ['# 本地建议 · ' + plain_text(note_id, 64), '', '> 仅合成实验；所有建议需人阅读。本文不会由 AI 自动批准或执行。',
                 f'- 建议标题：{plain_text(response["suggested_title"], 80)}', f'- 类型：{plain_text(response["type"], 16)}',
                 f'- 领域：{domains}', f'- 主题：{topics}', '', '## 候选链接']
        if not response['links']:
            lines.append('无。无候选或语境不适用是合法结果。')
        for index, link in enumerate(response['links']):
            # target_id is validated as a UUID before it can reach here, so the
            # wikilink target is ours; the alias comes from the target note (F07).
            # The link uses the target's CURRENT vault path so it resolves (R4).
            check_uuid(link['target_id'])
            lines += [f'### {index + 1}. {self.link_for(link["target_id"])}',
                      f'- 关系：{plain_text(link["relation"], 24)}', f'- 理由：{plain_text(link["reason"], 160)}']
        pid = plain_text(proposal['proposal_id'], 36)
        lines += ['', '## 人工操作', '',
                  f'本页对应的提议 ID：`{pid}`（批准时必须原样回传）',
                  '', f'全部批准：`python tools/lab.py review {plain_text(note_id, 36)} --proposal {pid} --yes`',
                  f'仅接受某条：`python tools/lab.py review {plain_text(note_id, 36)} --proposal {pid} --accept <候选UUID> --yes`',
                  f'拒绝全部链接：`python tools/lab.py review {plain_text(note_id, 36)} --proposal {pid} --reject-links "语义不匹配" --yes`']
        return '\n'.join(lines) + '\n'

    def read_json(self, path):
        return json.loads(self.safe_read(path))

    def _recover(self):
        """Replay pending events one by one. A corrupt, missing or inconsistent
        event is isolated and reported; it never blocks the healthy ones (F09).

        R1/R2: interrupted note transactions are resolved FIRST from the write-ahead
        journal, so recovery never depends on a half-written note being parseable.
        """
        journals = self.recover_journals()
        applied, orphaned, stale, quarantined = 0, 0, 0, list(journals['quarantined'])
        blocked_receipts = set(journals.get('blocked_receipts') or [])
        folder = self.path('Receipts')
        if not folder.exists():
            return {'already_applied': 0, 'replayed_orphaned_receipts': 0, 'marked_stale': 0,
                    'quarantined': quarantined, 'conflicts': journals['conflicts'],
                    'skipped_terminal': journals['skipped_terminal'],
                    'incomplete': journals['incomplete'], 'reobserved': journals['reobserved'],
                    'journals_completed': journals['completed'],
                    'journals_reapplied': journals['reapplied'],
                    'recovered_from_journal': journals['recovered_from_journal']}
        for path in sorted(folder.glob('*.json')):
            try:
                receipt = json.loads(path.read_text(encoding='utf-8'))
                if not isinstance(receipt, dict) or 'receipt_id' not in receipt or 'note_id' not in receipt:
                    raise ValueError('not a receipt object')
                note = self.find(receipt['note_id'])
            except (ValueError, VaultError, OSError, KeyError) as exc:
                quarantined.append({'file': path.name, 'reason': f'{type(exc).__name__}: {str(exc)[:80]}'})
                continue
            try:
                # Terminal events (stale/conflict/revoked) are finished; never replay them.
                if receipt.get('status') in TERMINAL_RECEIPT_STATES:
                    continue
                # A receipt whose journal could not be verified is ambiguous: do not publish.
                if receipt.get('receipt_id') in blocked_receipts:
                    quarantined.append({'file': path.name,
                                        'reason': 'journal for this receipt is unverifiable; not published'})
                    continue
                points_here = note['meta'].get('review_ref') == receipt['receipt_id']
                if points_here and receipt.get('status') == 'applied':
                    applied += 1
                elif receipt.get('status') == 'pending':
                    try:
                        self.apply_receipt(receipt['receipt_id'], expected_status='pending')
                        if points_here:
                            # Crash between applying and marking: reconcile, not replay.
                            applied += 1
                        else:
                            orphaned += 1
                    except VaultError as exc:
                        receipt['status'] = 'stale'
                        receipt['stale_reason'] = str(exc)[:200] or 'Source, candidates or a newer approval no longer match; not applied.'
                        atomic_write(path, (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
                        stale += 1
            except (VaultError, ValueError, OSError) as exc:
                quarantined.append({'file': path.name, 'reason': f'{type(exc).__name__}: {str(exc)[:80]}'})
        return {'already_applied': applied, 'replayed_orphaned_receipts': orphaned, 'marked_stale': stale,
                'quarantined': quarantined, 'conflicts': journals['conflicts'],
                'skipped_terminal': journals['skipped_terminal'],
                'incomplete': journals['incomplete'], 'reobserved': journals['reobserved'],
                'journals_completed': journals['completed'],
                'journals_reapplied': journals['reapplied'],
                'recovered_from_journal': journals['recovered_from_journal']}


def verify_proposal_identity(proposal):
    """Recompute the content hash; the ID must be bound to what the user read."""
    content = {'note_id': proposal.get('note_id'), 'source_revision': proposal.get('source_revision'),
               'input_hash': proposal.get('input_hash'), 'vocab_version': proposal.get('vocab_version'),
               'vocab_digest': proposal.get('vocab_digest'), 'privacy': proposal.get('privacy'),
               'model_id': proposal.get('model_id'), 'remote_status': proposal.get('remote_status'),
               'candidate_revisions': proposal.get('candidate_revisions'), 'response': proposal.get('response'),
               'remote_error': proposal.get('remote_error')}
    expected_id = str(uuid.uuid5(uuid.NAMESPACE_URL, 'kos-proposal:' + json_hash(content)))
    if proposal.get('envelope_version') != 2 or proposal.get('proposal_id') != expected_id \
            or proposal.get('content_hash') != json_hash(content):
        raise VaultError('Proposal identity does not match its content; review it again.')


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
