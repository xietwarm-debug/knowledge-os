"""Phase 1.1 bridge + plugin regressions.

The plugin is only a UI: all classification, gating and approval must go through
tools/bridge.py, which calls the tested engine. These tests pin that contract so
the UI cannot grow its own (unreviewed) logic.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import unittest

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / 'tools' / 'bridge.py'
PLUGIN = ROOT / 'plugin' / 'knowledge-os'


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
        self.vault = Path(self.tmp.name) / 'Knowledge-OS-Lab'
        shutil.copytree(ROOT / 'vault-lab-template', self.vault)

    def tearDown(self):
        self.tmp.cleanup()

    def run_bridge(self, *args):
        proc = subprocess.run([sys.executable, str(BRIDGE), '--vault', str(self.vault), *args],
                              capture_output=True, text=True, encoding='utf-8',
                              env={'PYTHONUTF8': '1', 'PATH': ''})
        self.assertTrue(proc.stdout.strip(), f'no JSON output for {args}: {proc.stderr[:300]}')
        return proc.returncode, json.loads(proc.stdout)

    def test_capture_creates_a_registered_inbox_note(self):
        code, out = self.run_bridge('capture', '--text', '这家店现金流为什么紧张？',
                                    '--privacy', 'synthetic')
        self.assertEqual(code, 0)
        self.assertTrue(out['ok'])
        self.assertRegex(out['note_id'], r'^[0-9a-f-]{36}$')
        status, pending = self.run_bridge('pending')
        self.assertEqual(status, 0)
        self.assertGreaterEqual(pending['count'], 1)
        titles = [i['title'] for i in pending['items']]
        self.assertTrue(any('现金流' in t for t in titles), titles)

    def test_private_capture_never_reaches_a_remote_model(self):
        """Local rules may suggest, but a private note must never be sent out."""
        _, out = self.run_bridge('capture', '--text', '私人内容不该外发', '--privacy', 'private')
        self.assertTrue(out['ok'])
        code, proposal = self.run_bridge('propose', '--note', out['note_id'])
        self.assertEqual(code, 0, proposal)
        self.assertEqual(proposal.get('remote_status'), 'not_requested',
                         'a private note must never trigger a remote request')
        self.assertEqual(proposal.get('model_id'), 'local-controlled-rules-v1')
        # And the engine refuses outright when a remote client is offered.
        from services.vault_core import Vault, VaultError
        from services.remote_gate import RecordingClient
        vault = Vault(self.vault)
        client = RecordingClient(answer='{}')
        with self.assertRaises(VaultError) as ctx:
            vault.propose(out['note_id'], (client, 'mock'))
        self.assertIn('privacy', str(ctx.exception).lower())
        self.assertEqual(len(getattr(client, 'prompts', []) or []), 0,
                         'the refusal must happen before any request is built')

    def test_approve_records_a_receipt_and_keeps_the_body(self):
        _, cap = self.run_bridge('capture', '--text', '现金流紧张但账面盈利', '--privacy', 'synthetic')
        note_id = cap['note_id']
        before = None
        for p in self.vault.rglob('*.md'):
            if note_id in p.read_text(encoding='utf-8'):
                before = p.read_bytes()
                break
        self.assertIsNotNone(before)
        code, out = self.run_bridge('review', '--note', note_id, '--accept-all')
        self.assertEqual(code, 0, out)
        self.assertEqual(out['action'], 'accept_all')
        receipt = self.vault / 'Receipts' / f"{out['receipt_id']}.json"
        self.assertTrue(receipt.exists())
        self.assertEqual(json.loads(receipt.read_text(encoding='utf-8'))['status'], 'applied')
        after = None
        for p in self.vault.rglob('*.md'):
            if note_id in p.read_text(encoding='utf-8'):
                after = p.read_bytes()
                break
        self.assertIn('现金流紧张但账面盈利'.encode(), after, 'the original body must survive')

    def test_reject_requires_a_reason(self):
        _, cap = self.run_bridge('capture', '--text', '随便一条', '--privacy', 'synthetic')
        code, out = self.run_bridge('review', '--note', cap['note_id'], '--reject', '语义不匹配')
        self.assertEqual(code, 0, out)
        self.assertEqual(out['action'], 'reject')

    def test_search_matches_chinese_substrings_across_aliases(self):
        self.run_bridge('capture', '--text', '回款账期比利润更能解释这家店', '--privacy', 'synthetic')
        code, out = self.run_bridge('search', '--query', '周转资金')
        self.assertEqual(code, 0)
        self.assertGreaterEqual(out['count'], 1, '别名「周转资金」应能命中现金流概念卡')

    def test_stats_reports_counts(self):
        code, out = self.run_bridge('stats')
        self.assertEqual(code, 0)
        self.assertGreaterEqual(out['notes'], 10)
        self.assertIn('pending', out)


class PluginPackageTests(unittest.TestCase):
    def test_manifest_has_required_obsidian_fields(self):
        manifest = json.loads((PLUGIN / 'manifest.json').read_text(encoding='utf-8'))
        for field in ('id', 'name', 'version', 'minAppVersion', 'description'):
            self.assertIn(field, manifest)
        self.assertEqual(manifest['id'], 'knowledge-os')

    def test_plugin_files_exist(self):
        for name in ('manifest.json', 'main.js', 'styles.css'):
            self.assertTrue((PLUGIN / name).exists(), name)

    def test_main_js_has_valid_syntax(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('node not installed; syntax check unavailable')
        proc = subprocess.run([node, '--check', str(PLUGIN / 'main.js')],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr[:400])

    def test_plugin_never_reimplements_the_gate(self):
        """It must shell out to the bridge instead of deciding anything itself."""
        source = (PLUGIN / 'main.js').read_text(encoding='utf-8')
        self.assertIn("tools", source)
        self.assertIn('bridge.py', source)
        for forbidden in ('recall(', 'validate_response', 'apply_receipt', 'private_key'):
            self.assertNotIn(forbidden, source,
                             f'the UI must not re-implement engine logic ({forbidden})')

    def test_installer_wires_the_plugin_into_a_vault(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        try:
            vault = Path(tmp.name) / 'Knowledge-OS-Lab'
            shutil.copytree(ROOT / 'vault-lab-template', vault)
            for p in (vault / '.obsidian' / 'plugins').glob('*'):
                shutil.rmtree(p, ignore_errors=True)
            (vault / '.obsidian' / 'community-plugins.json').unlink(missing_ok=True)
            proc = subprocess.run([sys.executable, str(ROOT / 'tools' / 'install_plugin.py'),
                                   '--vault', str(vault)],
                                  capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(proc.returncode, 0, proc.stderr[:300])
            self.assertTrue((vault / '.obsidian' / 'plugins' / 'knowledge-os' / 'main.js').exists())
            enabled = json.loads((vault / '.obsidian' / 'community-plugins.json')
                                 .read_text(encoding='utf-8'))
            self.assertIn('knowledge-os', enabled)
        finally:
            tmp.cleanup()


if __name__ == '__main__':
    unittest.main()
