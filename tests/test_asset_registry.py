import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.asset_registry import AssetRegistry
from services.vault_core import ROOT, VaultError


class AssetTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
        self.addCleanup(tmp.cleanup)
        self.lab = Path(tmp.name) / 'Knowledge-OS-Lab'
        shutil.copytree(ROOT / 'vault-lab-template', self.lab)
        self.shelf = self.lab / 'SyntheticAssets' / 'shelf'
        self.shelf.mkdir(parents=True)
        (self.shelf / '甲.txt').write_bytes(b'synthetic')
        self.reg = AssetRegistry(self.lab)
        self.reg.bind_root('desk', 'shelf')
        self.work = self.reg.create_work('合成作品', '测试作者', '读物')

    def add(self, name):
        return self.reg.register(self.work, 'desk', name, '合成初版')

    def test_formats_copies_rename_offline_and_portable_source(self):
        asset = self.add('甲.txt')
        (self.shelf / '乙.md').write_bytes(b'# synthetic')
        second = self.add('乙.md')
        self.assertNotEqual(asset, second)
        (self.shelf / '副本.txt').write_bytes(b'synthetic')
        self.assertEqual(self.add('副本.txt'), asset)
        self.assertEqual(self.add('副本.txt'), asset)
        ref = self.reg.create_source(asset, '合成索引.md')
        source = self.lab / 'Sources/合成索引.md'
        before = source.read_bytes()
        self.assertIn(ref.encode(), before)
        self.assertNotIn(str(self.lab).encode(), before)
        (self.shelf / '甲.txt').rename(self.shelf / '改名.txt')
        self.assertEqual(self.add('改名.txt'), asset)
        self.assertEqual([loc['availability'] for loc in self.reg.verify(asset)],
                         ['missing', 'available', 'available'])
        self.shelf.rename(self.shelf.with_name('relocated'))
        self.assertTrue(all(loc['availability'] == 'root_offline' for loc in self.reg.verify(asset)))
        self.reg.bind_root('desk', 'relocated')
        self.assertEqual(self.reg.verify(asset)[2]['availability'], 'available')
        self.assertEqual(before, source.read_bytes())
        with self.assertRaises(FileExistsError):
            self.reg.create_source(second, source.name)
        self.assertEqual(before, source.read_bytes())

    def test_same_path_changed_bytes_require_review(self):
        asset = self.add('甲.txt')
        (self.shelf / '甲.txt').write_bytes(b'new content')
        with self.assertRaises(VaultError):
            self.add('甲.txt')
        self.assertEqual(self.reg.verify(asset)[0]['availability'], 'changed')
        self.assertEqual(len(self.reg.load()['assets']), 1)
        self.assertEqual((self.shelf / '甲.txt').read_bytes(), b'new content')

    def test_failed_source_publish_never_exposes_partial_note(self):
        asset = self.add('甲.txt')
        folder = self.lab / 'Sources'
        original = set(folder.iterdir())
        with patch('services.asset_registry.os.fsync', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                self.reg.create_source(asset, '模拟失败.md')
        self.assertEqual(original, set(folder.iterdir()))
        self.assertEqual(self.reg.create_source(asset, '模拟失败.md'), 'asset:' + asset)

    def test_paths_are_confined(self):
        for path in ('..', '../escape.md', '/abs', 'C:/temp', 'a:stream', 'a\\b', 'COM1.txt', 'x.'):
            with self.subTest(path=path), self.assertRaises(VaultError):
                self.add(path)
        with self.assertRaises(VaultError):
            AssetRegistry(ROOT / 'Knowledge-OS-Lab')
        link = self.shelf / 'link.txt'
        try:
            link.symlink_to(self.shelf / '甲.txt')
        except OSError:
            self.skipTest('symbolic links unavailable')
        with self.assertRaises(VaultError):
            self.add('link.txt')

    def test_restore_preserves_registry_location_and_source(self):
        asset = self.add('甲.txt')
        self.reg.create_source(asset, '合成副本.md')
        parent = self.lab.parent / 'restore'
        restored = parent / self.lab.name
        shutil.copytree(self.lab, restored)
        recovered = AssetRegistry(restored)
        self.assertEqual(self.reg.load(), recovered.load())
        self.assertEqual(self.reg.roots(), recovered.roots())
        self.assertEqual(recovered.verify(asset)[0]['availability'], 'available')
        self.assertEqual((restored / 'Sources/合成副本.md').read_bytes(),
                         (self.lab / 'Sources/合成副本.md').read_bytes())
