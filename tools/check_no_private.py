"""Guard: no private note, receipt payload or key may be committed.

Scans git-tracked files for evidence that real (non-synthetic) content leaked
into the repository. Run it before every push; the delivery check calls it too.

    python tools/check_no_private.py            # scan tracked files
    python tools/check_no_private.py --staged   # scan what is about to be committed
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.vault_core import VaultError, read_note_bytes  # noqa: E402

VAULTS = ('Knowledge-OS-Lab', 'vault-lab-template')
SECRET_PATTERNS = {
    'openai_key': re.compile(r'sk-[A-Za-z0-9_-]{16,}'),
    'github_token': re.compile(r'gh[pous]_[A-Za-z0-9]{20,}'),
    'private_key_block': re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----'),
}
# These paths must never be tracked at all (mentions in docs are fine).
FORBIDDEN_PATHS = ('config/.proxy-key', 'config/models.local.json', 'config/assets.local.json')
# Notes that are allowed to be private in the repository: none.
SKIP_DIRS = {'.obsidian', 'Bases', 'Templates'}


def tracked_files(staged=False):
    args = ['git', 'diff', '--cached', '--name-only', '-z', '--diff-filter=ACMR'] if staged else \
           ['git', 'ls-files', '-z']
    out = subprocess.check_output(args, cwd=ROOT, text=True, encoding='utf-8')
    return [Path(line) for line in out.split('\0') if line]


def scan_private_notes(files):
    problems = []
    for rel in files:
        parts = rel.parts
        if not parts or parts[0] not in VAULTS:
            continue
        if any(part in SKIP_DIRS for part in parts) or rel.suffix != '.md':
            continue
        path = ROOT / rel
        if not path.is_file():
            continue
        try:
            note = read_note_bytes(path.read_bytes(), path)
        except VaultError:
            continue
        meta = note['meta']
        if meta.get('privacy') != 'synthetic' or meta.get('source_kind') != 'synthetic':
            problems.append(f'{rel}: private/personal note in the repository '
                            f"(privacy={meta.get('privacy')}, source_kind={meta.get('source_kind')})")
    return problems


def scan_receipts(files):
    problems = []
    for rel in files:
        if 'Receipts' not in rel.parts or rel.suffix != '.json':
            continue
        path = ROOT / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding='utf-8', errors='ignore')
        if '"privacy": "private"' in text or '"source_kind": "personal"' in text:
            problems.append(f'{rel}: receipt payload references private content')
    return problems


def scan_secrets(files):
    problems = []
    for rel in files:
        posix = rel.as_posix()
        if posix in FORBIDDEN_PATHS:
            problems.append(f'{posix}: local key/config file must never be tracked')
            continue
        path = ROOT / rel
        if not path.is_file() or path.suffix in ('.png', '.jpg', '.zip', '.pyc'):
            continue
        try:
            text = path.read_text(encoding='utf-8', errors='ignore')
        except OSError:
            continue
        for name, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                problems.append(f'{posix}: matches {name}')
    return problems


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--staged', action='store_true')
    args = parser.parse_args()
    files = tracked_files(staged=args.staged)
    problems = scan_private_notes(files) + scan_receipts(files) + scan_secrets(files)
    print(f'scanned {len(files)} files (staged={args.staged})')
    if problems:
        print('FAILED:')
        for p in problems:
            print('  - ' + p)
        return 1
    print('OK: no private notes, private receipts or keys in the repository')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
