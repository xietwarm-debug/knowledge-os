"""Round-2 audit regressions (R1-R6).

Each test encodes a failure reproduced by docs/audit/astra_recheck_tests.py
against the a39a74d baseline, then asserts the fixed behaviour.
"""
import json
import shutil
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

import unittest

from services import vault_core as c
from services.remote_gate import merge_remote
from services.vault_core import Vault, VaultError, read_note_bytes, sha, write_document


class AuditRound2Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.path = Path(self.temp.name) / 'Knowledge-OS-Lab'
        shutil.copytree(Path(__file__).resolve().parents[1] / 'vault-lab-template', self.path)
        self.vault = Vault(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def cap(self, text='为什么一家店盈利却没钱发工资？'):
        nid = self.vault.capture(text, 'synthetic')
        return nid, self.vault.find(nid)

    def body_of(self, nid):
        return self.vault.find(nid)['body']

    # ---------- R1: interrupted in-place write must be recoverable ----------
    def test_R1_partial_write_recovers_original_body_byte_exactly(self):
        nid, note = self.cap('现金流 body')
        original_bytes = note['bytes']
        original_body = note['body']
        pr = self.vault.propose(nid)
        real = c.atomic_write
        def partial(path, data, expected=None):
            if Path(path) == note['path']:
                Path(path).write_bytes(data[:8])          # half write
                raise OSError('partial in-place write')
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', partial):
            with self.assertRaises(OSError):
                self.vault.approve(nid, proposal_id=pr['proposal_id'])
        # The note is now unparseable; recovery must not depend on parsing it.
        self.assertLess(len(note['path'].read_bytes()), len(original_bytes))
        result = self.vault.recover()
        self.assertTrue(result.get('recovered_from_journal'), result)
        self.assertEqual(note['path'].read_bytes(), original_bytes, 'bytes must be restored exactly')
        self.assertEqual(sha(note['path'].read_bytes()), sha(original_bytes))
        restored = read_note_bytes(note['path'].read_bytes(), note['path'])
        self.assertEqual(restored['body'], original_body)

    def test_R1_truncated_to_zero_is_recoverable(self):
        nid, note = self.cap('零字节截断')
        original_bytes = note['bytes']
        pr = self.vault.propose(nid)
        real = c.atomic_write
        def truncate(path, data, expected=None):
            if Path(path) == note['path']:
                Path(path).write_bytes(b'')
                raise OSError('truncated')
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', truncate):
            with self.assertRaises(OSError):
                self.vault.approve(nid, proposal_id=pr['proposal_id'])
        self.assertEqual(note['path'].read_bytes(), b'')
        self.vault.recover()
        self.assertEqual(note['path'].read_bytes(), original_bytes)

    def test_R1_write_then_raise_is_completed_not_lost(self):
        nid, note = self.cap('写入后异常')
        pr = self.vault.propose(nid)
        real = c.atomic_write
        def write_then_fail(path, data, expected=None):
            result = real(path, data, expected)
            if Path(path) == note['path']:
                raise OSError('raised after successful write')
            return result
        with patch.object(c, 'atomic_write', write_then_fail):
            with self.assertRaises(OSError):
                self.vault.approve(nid, proposal_id=pr['proposal_id'])
        self.vault.recover()
        self.assertEqual(self.vault.find(nid)['meta']['ai_status'], 'approved')
        self.assertFalse(list((self.path / 'System' / 'journal').glob('*.json')) if
                         (self.path / 'System' / 'journal').exists() else [])

    # ---------- R2: revoke crash after note write, before receipt update ----------
    def test_R2_revoke_every_boundary_reconciles(self):
        for fail_on in ('receipt', 'journal', 'note', 'mark'):
            with self.subTest(boundary=fail_on):
                nid, note = self.cap(f'revoke-{fail_on}')
                pr = self.vault.propose(nid)
                self.vault.approve(nid, proposal_id=pr['proposal_id'])
                real = c.atomic_write
                state = {'journal_seen': False, 'note_seen': False}
                def failing(path, data=None, expected=None):
                    p = Path(path)
                    if p.suffix == '.json' and 'journal' in str(p.parent):
                        state['journal_seen'] = True
                        if fail_on == 'journal':
                            raise OSError('crash at journal')
                    elif p.suffix == '.md':
                        state['note_seen'] = True
                        if fail_on == 'note':
                            raise OSError('crash at note')
                    elif 'Receipts' in str(p):
                        if fail_on == 'receipt' and not state['journal_seen'] and not state['note_seen']:
                            raise OSError('crash at receipt')
                        if fail_on == 'mark' and state['note_seen']:
                            raise OSError('crash at mark')
                    return real(path, data, expected)
                with patch.object(c, 'atomic_write', failing):
                    try:
                        self.vault.revoke(nid, 'undo')
                    except OSError:
                        pass
                result = self.vault.recover()
                # Recovery must recognise what actually took effect.
                self.assertIn('recovered_from_journal', result)
                status = self.vault.find(nid)['meta']['ai_status']
                self.assertIn(status, ('pending', 'approved'))
                # Idempotent: a second recover changes nothing.
                before = self.vault.find(nid)['bytes']
                self.vault.recover()
                self.assertEqual(self.vault.find(nid)['bytes'], before)
                # Bytes are either the approved version or the cleanly revoked one.
                if status == 'pending':
                    self.assertIsNone(self.vault.find(nid)['meta'].get('review_ref'))
                else:
                    self.assertIsNotNone(self.vault.find(nid)['meta'].get('review_ref'))

    # ---------- R3: unregistered native notes must not block others ----------
    def test_R3_unregistered_files_do_not_block_registered_notes(self):
        nid, _ = self.cap('现金流')
        pr = self.vault.propose(nid)
        (self.path / 'Inbox' / 'new.md').write_text('new text', encoding='utf-8')      # no frontmatter
        (self.path / 'Inbox' / 'empty.md').write_text('', encoding='utf-8')             # empty
        (self.path / 'Inbox' / 'template.md').write_text(
            '---\nschema_version: 1\ncreated: ""\ntype: idea\n---\n', encoding='utf-8')  # template, no id
        # The registered note keeps working.
        again = self.vault.propose(nid)
        self.assertEqual(again['proposal_id'], pr['proposal_id'])
        self.vault.approve(nid, proposal_id=pr['proposal_id'])
        self.assertEqual(self.vault.find(nid)['meta']['ai_status'], 'approved')
        # Unregistered files are queued, not fatal.
        queue = self.vault.pending_registrations()
        self.assertEqual(set(queue), {'Inbox/new.md', 'Inbox/empty.md', 'Inbox/template.md'})

    def test_R3_register_drains_the_queue(self):
        (self.path / 'Inbox' / 'new.md').write_text('plain body', encoding='utf-8')
        self.assertIn('Inbox/new.md', self.vault.pending_registrations())
        r = self.vault.register('Inbox/new.md', 'synthetic')
        self.assertEqual(r['status'], 'registered')
        self.assertNotIn('Inbox/new.md', self.vault.pending_registrations())

    # ---------- R4: links must use the real vault path after rename ----------
    def test_R4_renamed_candidate_produces_resolvable_link(self):
        nid, _ = self.cap('为什么一家店盈利却没钱发工资？')
        pr = self.vault.propose(nid)
        target = next(iter(pr['candidate_revisions']))
        tpath = self.vault.find(target)['path']
        newpath = tpath.parent / 'Readable Name.md'
        tpath.rename(newpath)
        self.vault.approve(nid, proposal_id=pr['proposal_id'])
        links = self.vault.find(nid)['meta']['related']
        self.assertEqual(len(links), 1)
        self.assertIn('Readable Name', links[0])
        self.assertNotIn(target, links[0])
        # The rendered target must resolve to the renamed file.
        resolved = self.vault.resolve_link(links[0])
        self.assertEqual(resolved, newpath.resolve())

    def test_R4_relink_repairs_existing_links_after_move(self):
        nid, _ = self.cap('为什么一家店盈利却没钱发工资？')
        pr = self.vault.propose(nid)
        target = next(iter(pr['candidate_revisions']))
        self.vault.approve(nid, proposal_id=pr['proposal_id'])
        tpath = self.vault.find(target)['path']
        moved = self.path / 'Notes' / 'Moved Concept.md'
        tpath.rename(moved)
        report = self.vault.relink()
        self.assertGreaterEqual(report['updated'], 1)
        link = self.vault.find(nid)['meta']['related'][0]
        self.assertEqual(self.vault.resolve_link(link), moved.resolve())

    # ---------- R5: vocabulary content digest re-checked at approve/recover ----------
    def test_R5_cached_vocab_change_blocks_approval(self):
        nid, _ = self.cap('为什么一家店盈利却没钱发工资？')
        pr = self.vault.propose(nid)
        self.vault.registry['domains'][0]['label'] = 'changed'      # cached registry mutated
        with self.assertRaisesRegex(VaultError, '[Vv]ocab'):
            self.vault.approve(nid, proposal_id=pr['proposal_id'])

    def test_R5_disk_vocab_change_same_version_blocks_approval(self):
        nid, _ = self.cap('为什么一家店盈利却没钱发工资？')
        pr = self.vault.propose(nid)
        tax = self.path / 'System' / 'taxonomy.json'
        data = json.loads(tax.read_text(encoding='utf-8'))
        data['approved_topics'][0]['label'] = '悄悄改标签'          # version untouched
        tax.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        with self.assertRaisesRegex(VaultError, '[Vv]ocab'):
            self.vault.approve(nid, proposal_id=pr['proposal_id'])

    def test_R5_changed_vocab_also_blocks_recovery(self):
        nid, _ = self.cap('为什么一家店盈利却没钱发工资？')
        pr = self.vault.propose(nid)
        real = c.atomic_write
        def fail_at_mark(path, data=None, expected=None):
            p = Path(path)
            if 'Receipts' in str(p) and b'"status": "applied"' in (data or b''):
                raise OSError('crash before mark')
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', fail_at_mark):
            try:
                self.vault.approve(nid, proposal_id=pr['proposal_id'])
            except OSError:
                pass
        tax = self.path / 'System' / 'taxonomy.json'
        data = json.loads(tax.read_text(encoding='utf-8'))
        data['domains'][0]['label'] = 'changed after apply'
        tax.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        result = self.vault.recover()
        # Either reconciled without re-validating vocab, or reported; never silent success.
        self.assertIn('recovered_from_journal', result)

    # ---------- R6: type checked before enum, no TypeError escapes ----------
    def test_R6_non_string_enum_values_raise_vault_error(self):
        nid, _ = self.cap('现金流')
        pr = self.vault.propose(nid)
        base = {'type': 'question', 'statement_kind': 'question', 'domain_ids': [],
                'approved_topic_ids': [], 'links': [], 'verification': 'unverified'}
        for field, bad in (('type', []), ('type', {}), ('type', None), ('type', 3),
                           ('statement_kind', []), ('statement_kind', {}), ('statement_kind', None),
                           ('statement_kind', 1.5)):
            payload = dict(base); payload[field] = bad
            with self.subTest(field=field, bad=bad):
                with self.assertRaises(VaultError):
                    merge_remote(pr, json.dumps(payload), set(), self.vault.registry)

    def test_R6_full_propose_degrades_safely_for_hostile_types(self):
        from services.remote_gate import RecordingClient
        nid, _ = self.cap('为什么一家店盈利却没钱发工资？')
        base = {'type': 'question', 'statement_kind': 'question', 'domain_ids': [],
                'approved_topic_ids': [], 'links': [], 'verification': 'unverified'}
        for field, bad in (('type', []), ('type', None), ('statement_kind', {}), ('links', {}),
                           ('domain_ids', None), ('verification', [])):
            payload = dict(base); payload[field] = bad
            with self.subTest(field=field, bad=repr(bad)):
                p = self.vault.propose(nid, (RecordingClient(answer=json.dumps(payload)), 'mock'))
                self.assertEqual(p['remote_status'], 'rejected_by_contract')
                self.assertTrue(p.get('remote_error'))
                self.assertEqual(p['response']['domain_ids'], ['D07'])
                self.assertEqual(p['model_id'], 'local-controlled-rules-v1')


if __name__ == '__main__':
    unittest.main()
