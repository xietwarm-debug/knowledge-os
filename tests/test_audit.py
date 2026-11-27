from pathlib import Path
import tempfile
import unittest
from tools.audit import inventory


class AuditTests(unittest.TestCase):
    def test_read_only_aggregate(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'one.md').write_bytes(b'abc')
            (root/'secret.pdf').write_bytes(b'12345')
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            report = inventory(root)
            self.assertEqual(report['files'], 2)
            self.assertEqual(report['bytes'], 8)
            self.assertNotIn('secret.pdf', str(report))
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})

    def test_truncate(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(3):
                (Path(d)/f'{i}.md').write_text('x')
            self.assertTrue(inventory(d, 1)['truncated'])

    def test_skip_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'a.md').write_text('x')
            try:
                (root/'link').symlink_to(root/'a.md')
            except (OSError, NotImplementedError):
                self.skipTest('Symlink creation unavailable on this platform')
            report = inventory(root)
            self.assertEqual(report['files'], 1)
            self.assertEqual(report['links_skipped'], 1)

    def test_refuse_root(self):
        with self.assertRaises(ValueError):
            inventory(Path.cwd().anchor)

if __name__ == '__main__':
    unittest.main()
