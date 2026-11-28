"""Phase 1.1.1 P0 regressions: capture privacy, proposal binding, review actions.

Each test reproduces a defect that existed in c99c5ab and now pins the fix.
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
sys.path.insert(0, str(ROOT))


class BridgeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
        self.vault_path = Path(self.tmp.name) / 'Knowledge-OS-Lab'
        shutil.copytree(ROOT / 'vault-lab-template', self.vault_path)
        from services.vault_core import Vault
        self.vault = Vault(self.vault_path)

    def tearDown(self):
        self.tmp.cleanup()

    def bridge(self, *args, stdin=None):
        proc = subprocess.run([sys.executable, str(BRIDGE), '--vault', str(self.vault_path), *args],
                              input=stdin, capture_output=True, text=True, encoding='utf-8',
                              env={'PYTHONUTF8': '1', 'PATH': ''})
        self.assertTrue(proc.stdout.strip(), f'no JSON for {args}: {proc.stderr[:300]}')
        return proc.returncode, json.loads(proc.stdout)

    def capture(self, text, privacy=None):
        args = ['capture'] + (['--privacy', privacy] if privacy else [])
        code, out = self.bridge(*args, stdin=text)
        self.assertEqual(code, 0, out)
        return out


class P01CapturePrivacyTests(BridgeCase):
    def test_capture_titles_survive_collision_and_rename(self):
        text = '灵感｜春日花园/读书札记'
        first = self.capture(text, 'synthetic')['note_id']
        second = self.capture(text, 'synthetic')['note_id']
        a, b = self.vault.find(first), self.vault.find(second)
        self.assertEqual(a['path'].stem, '灵感｜春日花园 读书札记')
        self.assertEqual(b['path'].stem, a['path'].stem + '（2）')
        self.assertNotEqual(first, second)
        a['path'].rename(a['path'].with_name('春日读书.md'))
        self.assertEqual(self.vault.find(first)['body'].decode('utf-8'), text)
        self.assertEqual(self.vault.find(second)['body'], b['body'])

    def test_capture_defaults_to_private(self):
        out = self.capture('真实的私人记录，不该默认当成合成数据')
        self.assertEqual(out['privacy'], 'private')
        meta = self.vault.find(out['note_id'])['meta']
        self.assertEqual(meta['privacy'], 'private')
        self.assertEqual(meta['source_kind'], 'personal',
                         'a default capture must be personal, never synthetic')

    def test_explicit_synthetic_still_possible(self):
        out = self.capture('合成测试数据', 'synthetic')
        meta = self.vault.find(out['note_id'])['meta']
        self.assertEqual(meta['privacy'], 'synthetic')
        self.assertEqual(meta['source_kind'], 'synthetic')

    def test_private_body_never_travels_in_argv(self):
        source = BRIDGE.read_text(encoding='utf-8')
        self.assertNotIn("'--text'", source, 'the bridge must not accept the body as an argument')
        secret = '私人内容不得出现在命令行参数里'
        code, out = self.bridge('capture', stdin=secret)
        self.assertEqual(code, 0, out)
        stored = self.vault.find(out['note_id'])['body'].decode('utf-8')
        self.assertEqual(stored, secret)

    def test_capture_preserves_leading_and_trailing_whitespace(self):
        body = '\n\n  首行前面有空格与空行\n第二行\n\n'
        out = self.capture(body, 'synthetic')
        stored = self.vault.find(out['note_id'])['body'].decode('utf-8')
        self.assertEqual(stored, body, 'leading/trailing whitespace and newlines must be kept')
        self.assertTrue(out['whitespace_preserved'])


class P02ProposalBindingTests(BridgeCase):
    def _pending(self):
        _, out = self.bridge('pending')
        self.assertTrue(out['items'], 'need at least one pending note')
        return out['items'][0]

    def test_approval_requires_the_proposal_id(self):
        item = self._pending()
        code, out = self.bridge('review', '--note', item['note_id'], '--action', 'approve-all')
        self.assertEqual(code, 2)
        self.assertFalse(out['ok'])
        self.assertIn('proposal', out['error'])

    def test_approval_of_a_stale_proposal_is_refused_not_regenerated(self):
        item = self._pending()
        note_id = item['note_id']
        stale_id = item['proposal_id']
        # The note changes after the human read the proposal.
        note = self.vault.find(note_id)
        from services.vault_core import write_document
        meta = dict(note['meta']); meta['aliases'] = ['人工补充别名']
        note['path'].write_bytes(write_document(note, meta))
        code, out = self.bridge('review', '--note', note_id, '--proposal', stale_id,
                                '--action', 'approve-all')
        self.assertEqual(code, 2, out)
        self.assertFalse(out['ok'], 'a stale proposal must be refused, not silently regenerated')
        self.assertNotEqual(self.vault.find(note_id)['meta']['ai_status'], 'approved')

    def test_the_id_the_user_saw_is_the_one_approved(self):
        item = self._pending()
        receipt = self.vault.path('Receipts')
        before = {p.name for p in receipt.glob('*.json')} if receipt.exists() else set()
        code, out = self.bridge('review', '--note', item['note_id'],
                                '--proposal', item['proposal_id'], '--action', 'approve-all')
        self.assertEqual(code, 0, out)
        new = {p.name for p in receipt.glob('*.json')} - before
        self.assertEqual(len(new), 1)
        payload = json.loads((receipt / new.pop()).read_text(encoding='utf-8'))
        self.assertEqual(payload['proposal_id'], item['proposal_id'],
                         'the receipt must name the proposal the human reviewed')


class P03ReviewActionTests(BridgeCase):
    def _fresh_note(self, text='现金流为什么紧张？'):
        out = self.capture(text, 'synthetic')
        _, pending = self.bridge('pending')
        for item in pending['items']:
            if item['note_id'] == out['note_id']:
                return item
        self.fail('captured note missing from the queue')

    def test_approve_all_and_approve_no_links_differ(self):
        item = self._fresh_note()
        self.assertTrue(item['suggested_links'], 'the fixture should suggest at least one link')
        code, out = self.bridge('review', '--note', item['note_id'],
                                '--proposal', item['proposal_id'], '--action', 'approve-all')
        self.assertEqual(code, 0, out)
        after_all = self.vault.find(item['note_id'])['meta']['related']
        self.assertEqual(len(after_all), len(item['suggested_links']))

        item2 = self._fresh_note('另一个现金流问题，用于零链接批准')
        code, out = self.bridge('review', '--note', item2['note_id'],
                                '--proposal', item2['proposal_id'], '--action', 'approve-no-links')
        self.assertEqual(code, 0, out)
        self.assertEqual(self.vault.find(item2['note_id'])['meta']['related'], [],
                         'approve-no-links must publish classification only')
        self.assertEqual(self.vault.find(item2['note_id'])['meta']['ai_status'], 'approved')

    def test_partial_approval_keeps_only_the_selected_link(self):
        """Two candidates, keep one: the engine must honour exactly the selection."""
        from unittest.mock import patch
        out = self.capture('部分批准测试：现金流', 'synthetic')
        note_id = out['note_id']
        candidates = list(self.vault.candidates(note_id))
        self.assertGreaterEqual(len(candidates), 2, 'need two candidate concepts')
        chosen_pair = candidates[:2]
        with patch.object(type(self.vault), 'recall', lambda self, raw, exclude: chosen_pair):
            self.vault.propose(note_id)
        _, queue = self.bridge('pending')
        item = next(i for i in queue['items'] if i['note_id'] == note_id)
        self.assertEqual(len(item['suggested_links']), 2, item['suggested_links'])
        code, res = self.bridge('review', '--note', note_id, '--proposal', item['proposal_id'],
                                '--action', 'approve-selected', '--targets', chosen_pair[0])
        self.assertEqual(code, 0, res)
        related = self.vault.find(note_id)['meta']['related']
        self.assertEqual(len(related), 1, related)
        self.assertEqual(self.vault.find(chosen_pair[0])['path'], self.vault.resolve_link(related[0]),
                      'only the selected target may be published')

    def test_empty_selection_never_degrades_into_approve_all(self):
        item = self._fresh_note()
        code, out = self.bridge('review', '--note', item['note_id'],
                                '--proposal', item['proposal_id'], '--action', 'approve-selected',
                                '--targets', '')
        self.assertEqual(code, 2, out)
        self.assertFalse(out['ok'])
        self.assertIn('approve-no-links', out['error'],
                      'the user must be told the explicit zero-link action exists')
        self.assertEqual(self.vault.find(item['note_id'])['meta']['ai_status'], 'pending',
                         'nothing may be published')

    def test_reject_publishes_nothing_and_needs_a_reason(self):
        item = self._fresh_note()
        code, out = self.bridge('review', '--note', item['note_id'],
                                '--proposal', item['proposal_id'], '--action', 'reject')
        self.assertEqual(code, 2)
        self.assertIn('理由', out['error'])
        code, out = self.bridge('review', '--note', item['note_id'],
                                '--proposal', item['proposal_id'], '--action', 'reject',
                                '--reason', '语义不匹配')
        self.assertEqual(code, 0, out)
        note = self.vault.find(item['note_id'])
        self.assertEqual(note['meta']['ai_status'], 'pending')
        self.assertFalse(note['meta'].get('related'), 'a full rejection publishes no links')
        self.assertFalse(note['meta']['domains'], 'a full rejection publishes no domains')
        self.assertIsNone(note['meta'].get('review_ref'))


class P04QueueStateTests(BridgeCase):
    def _item(self):
        self.capture('队列状态测试：现金流', 'synthetic')
        _, pending = self.bridge('pending')
        return pending['items'][0]

    def test_defer_moves_the_note_to_the_deferred_queue(self):
        item = self._item()
        code, out = self.bridge('review', '--note', item['note_id'],
                                '--proposal', item['proposal_id'], '--action', 'defer')
        self.assertEqual(code, 0, out)
        _, queue = self.bridge('pending')
        deferred_ids = [i['note_id'] for i in queue['queue']['deferred']]
        pending_ids = [i['note_id'] for i in queue['queue']['pending']]
        self.assertIn(item['note_id'], deferred_ids)
        self.assertNotIn(item['note_id'], pending_ids)

    def test_reopen_returns_the_note_to_pending(self):
        item = self._item()
        self.bridge('review', '--note', item['note_id'],
                    '--proposal', item['proposal_id'], '--action', 'defer')
        code, out = self.bridge('review', '--note', item['note_id'], '--action', 'reopen')
        self.assertEqual(code, 0, out)
        _, queue = self.bridge('pending')
        self.assertIn(item['note_id'], [i['note_id'] for i in queue['queue']['pending']])

    def test_publish_then_revoke_restores_pending_and_keeps_history(self):
        item = self._item()
        self.bridge('review', '--note', item['note_id'],
                    '--proposal', item['proposal_id'], '--action', 'approve-all')
        _, queue = self.bridge('pending')
        self.assertIn(item['note_id'], [i['note_id'] for i in queue['queue']['published']])
        code, out = self.bridge('revoke', '--note', item['note_id'], '--reason', '误批准')
        self.assertEqual(code, 0, out)
        note = self.vault.find(item['note_id'])
        self.assertEqual(note['meta']['ai_status'], 'pending')
        self.assertIsNone(note['meta'].get('review_ref'))
        statuses = [json.loads(p.read_text(encoding='utf-8'))['status']
                    for p in (self.vault_path / 'Receipts').glob('*.json')]
        self.assertIn('applied', statuses, 'the original approval receipt is immutable')


class P05ConflictDigestTests(BridgeCase):
    def _conflict(self):
        from unittest.mock import patch
        from services import vault_core as c
        nid = self.vault.capture('冲突裁决测试原文', 'synthetic')
        proposal = self.vault.propose(nid)
        note = self.vault.find(nid)
        real = c.atomic_write
        def stop(path, data, expected=None):
            if Path(path) == note['path']:
                raise OSError('interrupted before note write')
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', stop):
            try:
                self.vault.approve(nid, proposal_id=proposal['proposal_id'])
            except OSError:
                pass
        note['path'].write_bytes(b'user version for the conflict')
        self.vault.recover()
        _, queue = self.bridge('pending')
        self.assertEqual(len(queue['queue']['conflicts']), 1)
        return queue['queue']['conflicts'][0]

    def test_resolution_requires_the_reviewed_digest(self):
        entry = self._conflict()
        code, out = self.bridge('resolve', '--journal', entry['journal_id'], '--choice', 'original')
        self.assertEqual(code, 2)
        self.assertIn('expected_sha', out['error'].replace('-', '_'))

    def test_resolution_with_a_wrong_digest_is_refused(self):
        entry = self._conflict()
        code, out = self.bridge('resolve', '--journal', entry['journal_id'],
                                '--choice', 'original', '--expected-sha', '0' * 64)
        self.assertEqual(code, 2, out)
        self.assertIn('版本', out['error'])

    def test_resolution_with_the_reviewed_digest_succeeds(self):
        entry = self._conflict()
        code, out = self.bridge('resolve', '--journal', entry['journal_id'],
                                '--choice', 'original', '--expected-sha', entry['current_sha'])
        self.assertEqual(code, 0, out)
        self.assertTrue(out['record']['restored_sha'])


if __name__ == '__main__':
    unittest.main()
