"""Read-only metadata inventory; no network, no file content, no per-file paths in output."""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import stat
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_EXTENSIONS = frozenset(
    '.md .canvas .base .pdf .epub .mobi .azw .azw3 .djvu .txt .html .htm .rtf '
    '.doc .docx .ppt .pptx .xls .xlsx .csv .tsv .json .yaml .yml .bib .ris '
    '.jpg .jpeg .png .gif .webp .svg .heic .mp3 .wav .m4a .flac .mp4 .mkv '
    '.mov .avi .webm .srt .vtt .zip .7z .rar .gz .tar'.split()
)


def special_link(path):
    info = path.lstat()
    return should_skip(info)


def should_skip(info):
    # Reparse points, offline and recall-on-access flags can describe placeholders.
    unsafe = (getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)
              | getattr(stat, 'FILE_ATTRIBUTE_OFFLINE', 0x1000) | 0x40000 | 0x400000)
    return (stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0)
            & unsafe))


def inventory(path, max_files=100000):
    supplied = Path(path).expanduser()
    if any(special_link(p) for p in (supplied, *supplied.absolute().parents)):
        raise ValueError('Do not authorize a symlink or reparse-point root.')
    root = supplied.resolve(strict=True)
    if not root.is_dir() or root == Path(root.anchor) or root == Path.home().resolve():
        raise ValueError('Authorize a specific directory, not a drive root or entire user home.')
    counts, sizes = Counter(), Counter()
    depth_counts, byte_counts = Counter(), Counter()
    errors = 0
    skipped_links = 0
    count = 0
    truncated = False
    def onerror(_):
        nonlocal errors
        errors += 1
    for current, dirs, files in os.walk(root, topdown=True, followlinks=False, onerror=onerror):
        depth = len(Path(current).relative_to(root).parts)
        safe = []
        for name in dirs:
            p = Path(current) / name
            try:
                if special_link(p):
                    skipped_links += 1
                else:
                    safe.append(name)
            except OSError:
                errors += 1
        dirs[:] = safe
        for name in files:
            if count >= max_files:
                truncated = True
                break
            p = Path(current) / name
            try:
                info = p.lstat()
                if should_skip(info) or not stat.S_ISREG(info.st_mode):
                    skipped_links += 1
                    continue
                size = info.st_size
            except OSError:
                errors += 1
                continue
            suffix = p.suffix.lower() or '(none)'
            if suffix != '(none)' and suffix not in PUBLIC_EXTENSIONS:
                suffix = '(other)'
            counts[suffix] += 1
            sizes[suffix] += size
            depth_counts[str(depth) if depth < 4 else '4+'] += 1
            if size:
                byte_counts[size] += 1
            count += 1
        if truncated:
            break
    return {'files': count, 'bytes': sum(sizes.values()), 'errors': errors, 'links_skipped': skipped_links,
            'files_by_directory_depth': dict(sorted(depth_counts.items())),
            'same_nonempty_size_groups': sum(n > 1 for n in byte_counts.values()),
            'files_in_same_size_groups': sum(n for n in byte_counts.values() if n > 1),
            'truncated': truncated, 'by_extension': {k: {'files': counts[k], 'bytes': sizes[k]} for k in sorted(counts)}}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config', action='store_true', help='Use config/assets.local.json, user-reviewed roots')
    p.add_argument('--root', action='append', default=[], help='Specific authorized directory, repeatable')
    p.add_argument('--confirm-read-only', action='store_true')
    p.add_argument('--max-files', type=int, default=100000)
    args = p.parse_args(argv)
    if not args.confirm_read_only or not 1 <= args.max_files <= 500000:
        p.error('Explicit authorization and max-files 1..500000 required.')
    roots = list(args.root)
    if args.config:
        try:
            obj = json.loads((ROOT/'config'/'assets.local.json').read_text(encoding='utf-8'))
            approved = obj['authorized_roots']
            if not isinstance(approved, list) or any(not isinstance(x, str) for x in approved):
                raise ValueError
            roots.extend(approved)
        except (OSError, ValueError, KeyError, TypeError):
            p.error('Invalid assets.local.json.')
    if not roots or len(roots) > 10:
        p.error('Specify 1..10 explicitly authorized directories.')
    out = ROOT/'reports'/'local'
    destination = out.resolve()
    if out.is_symlink() or not destination.is_relative_to(ROOT.resolve()):
        p.error('Unsafe report directory.')
    def check_separation():
        destination = out.resolve()
        if out.is_symlink() or not destination.is_relative_to(ROOT.resolve()):
            p.error('Unsafe report directory.')
        for path in roots:
            source = Path(path).expanduser().resolve()
            if destination.is_relative_to(source) or source.is_relative_to(destination):
                p.error('Report directory must be separate from authorized sources.')
    check_separation()
    results = []
    for i, path in enumerate(roots, 1):
        try:
            results.append({'root_id': f'root-{i}', **inventory(path, args.max_files)})
        except (OSError, ValueError):
            results.append({'root_id': f'root-{i}', 'status': 'blocked', 'reason': 'Invalid or inaccessible directory.'})
    out.mkdir(parents=True, exist_ok=True)
    name = out / f'audit-{datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")}-{uuid4().hex[:8]}.json'
    check_separation()
    with name.open('x', encoding='utf-8') as f:
        json.dump({'roots': results, 'note': 'Metadata only; no complete asset audit or duplication test.'}, f, indent=2)
    print(json.dumps({'report': str(name.relative_to(ROOT)), 'roots': len(results),
                      'blocked': sum(r.get('status') == 'blocked' for r in results)}))
    return int(any(r.get('status') == 'blocked' or r.get('truncated') or r.get('errors') for r in results))

if __name__ == '__main__':
    raise SystemExit(main())
