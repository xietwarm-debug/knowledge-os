"""Parse the G02 §9.1 anchor registry and verify the fixture concept notes.

The registry is the single source of truth; the 24 existing candidate notes must
agree with it, and N25..N30 are generated from it. Read-only unless --write.

    python sandbox/fixtures/build_world30.py            # verify only
    python sandbox/fixtures/build_world30.py --write    # regenerate N25..N30
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.vault_core import read_note_bytes  # noqa: E402

G02 = ROOT / 'G02_AI_KNOWLEDGE_DISCOVERY.md'
CANDIDATES = ROOT / 'sandbox' / 'fixtures' / 'candidate_notes'
UUID_TEMPLATE = '00000000-0000-4000-8000-{:012d}'

ROW = re.compile(
    r'^\|\s*\*\*`(N\d{2})`\*\*\s*\|'
    r'\s*`\.\.\.(\d{12})`\s*\|'
    r'\s*\*\*(?P<title>[^*]+)\*\*\s*\|'
    r'\s*`(?P<domains>\[[^\]]*\])`\s*\|'
    r'\s*(?P<rest>.+?)\s*\|\s*$')


def parse_registry():
    """Return {code: {code, id, title, domains, aliases, note}} from §9.1."""
    lines = G02.read_text(encoding='utf-8').splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith('### 9.1'))
    end = next(i for i, l in enumerate(lines) if l.startswith('### 9.2'))
    registry = {}
    for line in lines[start:end]:
        m = ROW.match(line)
        if not m:
            continue
        code = m.group(1)
        uuid = UUID_TEMPLATE.format(int(m.group(2)))
        domains = json.loads(m.group('domains'))
        rest = m.group('rest')
        alias_match = re.search(r'别名：`(\[[^\]]*\])`', rest)
        aliases = json.loads(alias_match.group(1)) if alias_match else []
        tail = rest.split('；', 1)
        mechanism = tail[1].strip() if len(tail) > 1 else ''
        registry[code] = {'code': code, 'id': uuid, 'title': m.group('title').strip(),
                          'domains': domains, 'aliases': aliases, 'mechanism': mechanism}
    return registry


def render_note(entry):
    aliases = json.dumps(entry['aliases'], ensure_ascii=False)
    domains = json.dumps(entry['domains'], ensure_ascii=False)
    body = (f"# {entry['title']}\n\n{entry['mechanism']}\n")
    return (
        '---\n'
        f'id: "{entry["id"]}"\n'
        'type: concept\n'
        'created: "2026-11-27T00:00:00Z"\n'
        f'domains: {domains}\n'
        'topics: []\n'
        'source_kind: synthetic\n'
        'verification: unverified\n'
        'understanding: not_assessed\n'
        'ai_status: pending\n'
        'privacy: synthetic\n'
        'schema_version: 1\n'
        f'aliases: {aliases}\n'
        '---\n'
        f'{body}')


def read_fixture(path):
    note = read_note_bytes(path.read_bytes(), path)
    body = note['body'].decode('utf-8')
    title = next((l.lstrip('# ').strip() for l in body.splitlines() if l.strip().startswith('#')),
                 '')
    return {'id': note['meta']['id'], 'domains': note['meta']['domains'],
            'aliases': note['meta'].get('aliases', []), 'title': title}


def verify(registry):
    problems = []
    present = {p.stem.upper() for p in CANDIDATES.glob('n*.md')}
    for code, entry in registry.items():
        path = CANDIDATES / f'{code.lower()}.md'
        if not path.exists():
            problems.append(f'{code}: missing fixture file (expected {path.name})')
            continue
        got = read_fixture(path)
        if got['id'] != entry['id']:
            problems.append(f'{code}: id {got["id"]} != registry {entry["id"]}')
        if sorted(got['domains']) != sorted(entry['domains']):
            problems.append(f'{code}: domains {got["domains"]} != registry {entry["domains"]}')
        if sorted(got['aliases']) != sorted(entry['aliases']):
            problems.append(f'{code}: aliases {got["aliases"]} != registry {entry["aliases"]}')
        if got['title'] != entry['title']:
            problems.append(f'{code}: title {got["title"]!r} != registry {entry["title"]!r}')
    extra = present - set(registry)
    if extra:
        problems.append(f'extra fixture files not in the registry: {sorted(extra)}')
    return problems


def write_missing(registry):
    written = []
    for code, entry in registry.items():
        path = CANDIDATES / f'{code.lower()}.md'
        if path.exists():
            continue
        path.write_text(render_note(entry), encoding='utf-8', newline='\n')
        written.append(path.name)
    return written


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--json', default=None)
    args = parser.parse_args()
    registry = parse_registry()
    if args.write:
        written = write_missing(registry)
        print('written:', written or '(nothing missing)')
    problems = verify(registry)
    summary = {'registry_nodes': len(registry), 'problems': problems,
               'codes': sorted(registry)}
    if args.json:
        Path(args.json).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n',
                                   encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if problems else 0


if __name__ == '__main__':
    raise SystemExit(main())
