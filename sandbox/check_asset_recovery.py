"""Rehearse metadata-only inventory and restoration with generated files in sandbox/."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

SANDBOX = Path(__file__).resolve().parent
PROJECT = SANDBOX.parent


def manifest(directory):
    # This helper is called only on the generated fixture, never on user assets.
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob('*') if p.is_file()}


def main():
    with TemporaryDirectory(dir=SANDBOX) as temporary:
        work = Path(temporary)
        source = work / 'synthetic'
        source.mkdir()
        (source / 'course').mkdir()
        (source / 'capture.md').write_bytes(b'# Untouched capture\r\n')
        (source / 'course' / 'index.md').write_bytes(b'[[capture]]\n')
        (source / 'course' / 'example.pdf').write_bytes(b'%PDF-synthetic metadata fixture\n')
        (source / 'opaque.unusual').write_bytes(b'example\n')
        original = manifest(source)
        result = subprocess.run(
            [sys.executable, '-m', 'tools.audit', '--root', str(source), '--confirm-read-only'],
            cwd=PROJECT, capture_output=True, text=True, check=True,
        )
        location = json.loads(result.stdout)['report']
        inventory = json.loads((PROJECT / location).read_text(encoding='utf-8'))['roots'][0]
        expected_bytes = sum(p.stat().st_size for p in source.rglob('*') if p.is_file())
        assert inventory['files'] == 4 and inventory['bytes'] == expected_bytes
        assert inventory['errors'] == 0 and not inventory['truncated']
        assert inventory['by_extension']['(other)']['files'] == 1
        assert manifest(source) == original

        archive = work / 'snapshot.zip'
        with ZipFile(archive, 'w') as snapshot:
            for name in sorted(original):
                snapshot.write(source / name, name)
        restored = work / 'restored'
        with ZipFile(archive) as snapshot:
            snapshot.extractall(restored)  # Archive created from this fixture above.
        assert manifest(restored) == original
        print(json.dumps({'inventory': inventory, 'report': location, 'source_files_unchanged': len(original),
                          'restored_files_matching_sha256': len(original)}, indent=2))


if __name__ == '__main__':
    main()
