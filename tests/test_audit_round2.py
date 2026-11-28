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
    def test_R1_partial_write_preserves_original_byte_exactly(self):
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
        # D01: a half written file is an UNKNOWN version, not proof of authorship.
        # Nothing is overwritten; every version is preserved byte-for-byte.
        self.assertLess(len(note['path'].read_bytes()), len(original_bytes))
        result = self.vault.recover()
        self.assertEqual(result['conflicts'], 1, result)
        self.assertEqual(result['recovered_from_journal'], 0, 'no heuristic auto-repair is allowed')
        self.assertEqual(note['path'].read_bytes(), original_bytes[:8],
                         'the half written bytes stay in place for a human decision')
        preserved = self.preserved_versions(note['path'])
        self.assertIn(sha(original_bytes), preserved, 'the original version must be recoverable')
        self.assertEqual(preserved[sha(original_bytes)], original_bytes, 'byte-identical original')
        restored = read_note_bytes(preserved[sha(original_bytes)], note['path'])
        self.assertEqual(restored['body'], original_body)

    def preserved_versions(self, note_path):
        """All version blobs preserved in the conflict bundle, keyed by SHA."""
        out = {}
        for p in (self.path / 'System' / 'conflicts').rglob('*.bin'):
            out[sha(p.read_bytes())] = p.read_bytes()
        return out

    def test_R1_truncated_to_zero_is_preserved_not_overwritten(self):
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
        result = self.vault.recover()
        self.assertEqual(result['conflicts'], 1, result)
        self.assertEqual(note['path'].read_bytes(), b'', 'an emptied file is not auto-filled')
        preserved = self.preserved_versions(note['path'])
        self.assertEqual(preserved[sha(original_bytes)], original_bytes,
                         'the original version must be recoverable byte-exactly')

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
    # Expected end state per revoke crash boundary (asserted exactly, per audit):
    #   receipt : revoke never started        -> note approved, review_ref=approval,
    #                                            no revoke receipt, no journal
    #   journal : revoke receipt pending      -> recover completes it via the gate
    #   note    : receipt+journal present     -> recover re-publishes via the gate
    #   mark    : note written, journal there -> recover only marks it applied
    R2_BOUNDARIES = {
        'receipt': {'ai_status': 'approved', 'expect_revoke': False},
        'journal': {'ai_status': 'pending', 'expect_revoke': True},
        'note': {'ai_status': 'pending', 'expect_revoke': True},
        'mark': {'ai_status': 'pending', 'expect_revoke': True},
    }

    def test_R2_revoke_every_boundary_reconciles(self):
        for fail_on, expected in self.R2_BOUNDARIES.items():
            with self.subTest(boundary=fail_on):
                nid, note = self.cap(f'revoke-{fail_on}')
                pr = self.vault.propose(nid)
                approval_rid = self.vault.approve(nid, proposal_id=pr['proposal_id'])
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
                self.vault.recover()
                current = self.vault.find(nid)
                self.assertEqual(current['meta']['ai_status'], expected['ai_status'],
                                 f'{fail_on}: wrong note status after recovery')
                if expected['ai_status'] == 'approved':
                    self.assertEqual(current['meta'].get('review_ref'), approval_rid,
                                     f'{fail_on}: the approval must still be the current decision')
                else:
                    self.assertIsNone(current['meta'].get('review_ref'),
                                      f'{fail_on}: a completed revoke must clear review_ref')
                    self.assertFalse(current['meta'].get('related'),
                                     f'{fail_on}: a completed revoke must clear published links')
                revokes = {r['receipt_id']: r['status'] for r in
                           (json.loads(p.read_text(encoding='utf-8')) for p in (self.path / 'Receipts').glob('*.json'))
                           if r.get('action') == 'revoke' and r.get('note_id') == nid}
                if expected['expect_revoke']:
                    self.assertEqual(sorted(revokes.values()), ['applied'],
                                     f'{fail_on}: revoke receipt must record success')
                else:
                    self.assertEqual(revokes, {}, f'{fail_on}: no revoke receipt should exist')
                approval = json.loads((self.path / 'Receipts' / f'{approval_rid}.json').read_text(encoding='utf-8'))
                self.assertEqual(approval['status'], 'applied', f'{fail_on}: approval history is immutable')
                # Idempotent across further recoveries.
                def fingerprint():
                    return (self.vault.find(nid)['bytes'],
                            json.dumps({r['receipt_id']: r['status'] for r in
                                        (json.loads(p.read_text(encoding='utf-8'))
                                         for p in (self.path / 'Receipts').glob('*.json'))
                                        if r.get('action') == 'revoke' and r.get('note_id') == nid},
                                       sort_keys=True))
                before = fingerprint()
                for _ in range(2):
                    self.vault.recover()
                    self.assertEqual(fingerprint(), before, f'{fail_on}: recovery must be idempotent')
                journal_dir = self.path / 'System' / 'journal'
                self.assertEqual(sorted(p.name for p in journal_dir.glob('*.json')) if journal_dir.exists() else [],
                                 [], f'{fail_on}: no active journal may remain')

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
        """A NOT-yet-effective transaction must be re-validated against the vocabulary."""
        nid, _ = self.cap('为什么一家店盈利却没钱发工资？')
        pr = self.vault.propose(nid)
        note = self.vault.find(nid)
        real = c.atomic_write
        def fail_before_note(path, data=None, expected=None):
            if Path(path) == note['path']:
                raise OSError('interrupted before note write')
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', fail_before_note):
            try:
                self.vault.approve(nid, proposal_id=pr['proposal_id'])
            except OSError:
                pass
        # Vocabulary content changes while the transaction is still not effective.
        tax = self.path / 'System' / 'taxonomy.json'
        data = json.loads(tax.read_text(encoding='utf-8'))
        data['domains'][0]['label'] = 'changed after apply'
        tax.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        result = self.vault.recover()
        after = self.vault.find(nid)
        # Explicit: the stale approval must NOT be published.
        self.assertEqual(result['journals_reapplied'], 0, result)
        self.assertEqual(after['meta']['ai_status'], 'pending', 'must not become approved')
        self.assertFalse(after['meta'].get('related'), 'no links may be published')
        self.assertIsNone(after['meta'].get('review_ref'))
        statuses = [json.loads(p.read_text(encoding='utf-8')).get('status')
                    for p in (self.path / 'Receipts').glob('*.json')]
        self.assertIn('stale', statuses, 'the receipt must record the refusal')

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
