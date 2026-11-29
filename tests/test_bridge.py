"""Bridge (protocol v2) + plugin packaging regressions.

The plugin is only a UI: classification, gating and approval must go through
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

    def run_bridge(self, *args, stdin=None):
        proc = subprocess.run([sys.executable, str(BRIDGE), '--vault', str(self.vault), *args],
                              input=stdin, capture_output=True, text=True, encoding='utf-8',
                              env={'PYTHONUTF8': '1', 'PATH': ''})
        self.assertTrue(proc.stdout.strip(), f'no JSON output for {args}: {proc.stderr[:300]}')
        return proc.returncode, json.loads(proc.stdout)

    def test_explicit_title_is_searchable_and_separate_from_original_body(self):
        from services.vault_core import Vault
        body = '  第一行不是标题。\n第二行  '
        code, out = self.run_bridge('capture', '--structured', stdin=json.dumps(
            {'title': '独立标题', 'body': body}, ensure_ascii=False))
        self.assertEqual(code, 0, out)
        note = Vault(self.vault).find(out['note_id'])
        self.assertEqual(note['body'], body.encode())
        self.assertEqual(note['path'].stem, '独立标题')
        _, found = self.run_bridge('search', '--query', '独立标题')
        self.assertEqual(found['items'][0]['title'], '独立标题')
        _, pending = self.run_bridge('pending')
        self.assertEqual(next(i for i in pending['items'] if i['note_id'] == out['note_id'])['title'], '独立标题')

    def test_capture_creates_a_registered_inbox_note(self):
        code, out = self.run_bridge('capture', stdin='这家店现金流为什么紧张？')
        self.assertEqual(code, 0, out)
        self.assertTrue(out['ok'])
        self.assertRegex(out['note_id'], r'^[0-9a-f-]{36}$')
        _, queue = self.run_bridge('pending')
        titles = [i['title'] for i in queue['items']]
        self.assertTrue(any('现金流' in t for t in titles), titles)

    def test_native_note_review_stays_focused_and_preserves_body(self):
        from services.vault_core import Vault
        vault = Vault(self.vault)
        path = 'Inbox/测试店铺.md'
        body = '  现金流紧张但账面盈利\r\n第二行  '.encode()
        (self.vault / path).write_bytes(body)
        _, first = self.run_bridge('register', stdin=path)
        _, again = self.run_bridge('register', stdin=path)
        note_id = first['note_id']
        self.assertEqual(again['note_id'], note_id)
        _, queue = self.run_bridge('pending', '--note', note_id)
        self.assertEqual(queue['count'], 1)
        item, = queue['items']
        self.assertEqual(item['title'], '测试店铺')
        self.assertEqual(vault.find(note_id)['meta']['privacy'], 'private')
        code, result = self.run_bridge('review', '--note', note_id, '--proposal',
                                       item['proposal_id'], '--action', 'approve-all')
        self.assertEqual(code, 0, result)
        _, queue = self.run_bridge('pending', '--note', note_id)
        published, = queue['queue']['published']
        self.assertTrue(published['related'])
        self.assertEqual(vault.find(note_id)['body'], body)

    def test_deferring_removes_one_item_from_home_count(self):
        _, cap = self.run_bridge('capture', stdin='测试稍后处理')
        _, queue = self.run_bridge('pending', '--note', cap['note_id'])
        _, before = self.run_bridge('stats')
        code, out = self.run_bridge('review', '--note', cap['note_id'], '--proposal',
                                    queue['items'][0]['proposal_id'], '--action', 'defer')
        self.assertEqual(code, 0, out)
        _, after = self.run_bridge('stats')
        self.assertEqual(after['pending'], before['pending'] - 1)

    def test_title_only_private_note_with_unregistered_neighbors(self):
        from unittest.mock import Mock, patch
        from types import SimpleNamespace
        from services.vault_core import Vault
        from tools.bridge import cmd_pending

        vault = Vault(self.vault)
        (self.vault / 'Notes/普通草稿.md').write_text('未登记', encoding='utf-8')
        relative = 'Inbox/合成食谱.md'
        (self.vault / relative).write_bytes(b'')
        _, registered = self.run_bridge('register', stdin=relative)
        note_id = registered['note_id']
        client = Mock()
        with patch('services.model_adapter.build_client', return_value=(client, 'test')):
            item, = cmd_pending(vault, SimpleNamespace(note=note_id))['items']
        self.assertEqual(item['title'], '合成食谱')
        self.assertEqual(item['privacy'], 'private')
        self.assertEqual(item['suggested_links'], [])
        self.assertEqual(item['remote_status'], 'not_requested')
        self.assertFalse(client.mock_calls)
        self.assertEqual(vault.find(note_id)['body'], b'')

    def test_approve_records_a_receipt_and_keeps_the_body(self):
        body = '现金流紧张但账面盈利'
        _, cap = self.run_bridge('capture', '--privacy', 'synthetic', stdin=body)
        note_id = cap['note_id']
        _, queue = self.run_bridge('pending')
        item = next(i for i in queue['items'] if i['note_id'] == note_id)
        code, out = self.run_bridge('review', '--note', note_id,
                                    '--proposal', item['proposal_id'], '--action', 'approve-all')
        self.assertEqual(code, 0, out)
        receipt = self.vault / 'Receipts' / f"{out['receipt_id']}.json"
        self.assertTrue(receipt.exists())
        self.assertEqual(json.loads(receipt.read_text(encoding='utf-8'))['status'], 'applied')
        stored = next(p for p in self.vault.rglob('*.md') if note_id in p.read_text(encoding='utf-8'))
        self.assertIn(body.encode(), stored.read_bytes(), 'the original body must survive')

    def test_private_capture_never_reaches_a_remote_model(self):
        _, out = self.run_bridge('capture', stdin='私人内容不该外发')
        self.assertEqual(out['privacy'], 'private')
        _, proposal = self.run_bridge('propose', '--note', out['note_id'])
        # Local rules may suggest locally (nothing leaves the machine), but no
        # remote request may ever be prepared for a private note.
        self.assertEqual(proposal['proposal']['remote_status'], 'not_requested')
        self.assertEqual(proposal['proposal']['model_id'], 'local-controlled-rules-v1')
        # And with a model client offered, the engine refuses outright.
        from services.vault_core import Vault, VaultError
        from services.remote_gate import RecordingClient
        vault = Vault(self.vault)
        client = RecordingClient(answer='{}')
        with self.assertRaises(VaultError) as ctx:
            vault.propose(out['note_id'], (client, 'mock'))
        self.assertIn('privacy', str(ctx.exception).lower())
        self.assertEqual(len(getattr(client, 'prompts', []) or []), 0,
                         'the refusal must happen before any request is built')

    def test_search_matches_chinese_substrings_across_aliases(self):
        self.run_bridge('capture', '--privacy', 'synthetic', stdin='回款账期比利润更能解释这家店')
        code, out = self.run_bridge('search', '--query', '周转资金')
        self.assertEqual(code, 0)
        self.assertGreaterEqual(out['count'], 1, '别名「周转资金」应能命中现金流概念卡')

    def test_stats_reports_counts(self):
        code, out = self.run_bridge('stats')
        self.assertEqual(code, 0)
        self.assertGreaterEqual(out['notes'], 10)
        self.assertIn('pending', out)

    def test_engine_command_reports_the_trust_boundary(self):
        code, out = self.run_bridge('engine')
        self.assertEqual(code, 0, out)
        self.assertIn('rule_engine', out)
        self.assertIn('local_model', out)
        self.assertTrue(out['remote']['synthetic_only'])
        self.assertIn('trusts_private', out['local_model'])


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
        source = (PLUGIN / 'main.js').read_text(encoding='utf-8')
        self.assertIn('bridge.py', source)
        for forbidden in ('recall(', 'validate_response', 'apply_receipt', 'private_key'):
            self.assertNotIn(forbidden, source,
                             f'the UI must not re-implement engine logic ({forbidden})')

    def test_plugin_defaults_capture_to_private(self):
        source = (PLUGIN / 'main.js').read_text(encoding='utf-8')
        self.assertIn("defaultPrivacy: 'private'", source)
        self.assertIn("this.privacy = plugin.settings.defaultPrivacy === 'synthetic' ? 'synthetic' : 'private'",
                      source)

    def test_plugin_sends_the_body_over_stdin(self):
        source = (PLUGIN / 'main.js').read_text(encoding='utf-8')
        self.assertIn('child.stdin.write', source, 'the private body must be piped, not passed as argv')

    def test_plugin_exposes_the_four_review_actions(self):
        source = (PLUGIN / 'main.js').read_text(encoding='utf-8')
        for action in ("'approve-all'", "'approve-selected'", "'approve-no-links'", "'reject'"):
            self.assertIn(action, source)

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
