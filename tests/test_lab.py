import json
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from services.vault_core import Vault, VaultError, read_note, read_note_bytes, sha, write_document
from tools import lab
from tools.lab import main


class LabTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.path = Path(self.temp.name) / 'Knowledge-OS-Lab'
        self.assertEqual(main(['--vault', str(self.path), 'init']), 0)
        self.vault = Vault(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def capture(self, text):
        note_id = self.vault.capture(text, 'synthetic')
        return note_id, self.vault.find(note_id)

    def test_vault_is_synthetic_and_has_navigation(self):
        self.assertTrue((self.path / '.obsidian' / 'app.json').exists())
        self.assertEqual(sum('![[Bases/D' in p.read_text(encoding='utf-8') for p in (self.path / 'World').glob('*.md')), 12)
        self.assertTrue((self.path / 'START-HERE.md').exists())
        self.assertGreaterEqual(len(self.vault.candidates()), 8)

    def test_capture_propose_approve_and_raw_immutable(self):
        note_id, note = self.capture('为什么一家店盈利却没钱发工资？')
        before = note['body']
        proposal = self.vault.propose(note_id)
        self.assertEqual(proposal['response']['domain_ids'], ['D07'])
        self.assertIn('T-0006', proposal['response']['approved_topic_ids'])
        receipt_id = self.vault.approve(note_id)
        after = self.vault.find(note_id)
        self.assertEqual(after['body'], before)
        self.assertEqual(after['meta']['ai_status'], 'approved')
        self.assertEqual(after['meta']['review_ref'], receipt_id)
        self.assertFalse(self.vault.apply_receipt(receipt_id))

    def test_cold_chain_art_disambiguation(self):
        note_id, _ = self.capture('展览上的“冷链”是画作标题，我想记录灰蓝配色。')
        proposal = self.vault.propose(note_id)
        self.assertEqual(proposal['response']['links'], [])
        self.assertEqual(proposal['response']['domain_ids'], [])

    def test_same_capture_same_proposal_and_selected_links(self):
        note_id, _ = self.capture('为什么周转资金不足而账面盈利？')
        first = self.vault.propose(note_id)
        second = self.vault.propose(note_id)
        self.assertEqual(first['proposal_id'], second['proposal_id'])
        allowed = list(first['candidate_revisions'])
        self.vault.approve(note_id, allowed[:1])
        self.assertLessEqual(len(self.vault.find(note_id)['meta']['related']), 1)

    def test_reject_links_still_publishes_domains(self):
        note_id, _ = self.capture('如何理解周转资金与现金周转？')
        self.vault.propose(note_id)
        self.vault.approve(note_id, reject_reason='候选语义不准确')
        note = self.vault.find(note_id)
        self.assertEqual(note['meta']['related'], [])
        self.assertEqual(note['meta']['domains'], ['D07'])

    def test_source_change_rejected_without_overwrite(self):
        note_id, note = self.capture('如何理解周转资金？')
        self.vault.propose(note_id)
        note['path'].write_bytes(note['bytes'] + b'\nuser edit')
        with self.assertRaisesRegex(VaultError, 'Stale proposal'):
            self.vault.approve(note_id)
        self.assertTrue(note['path'].read_bytes().endswith(b'user edit'))

    def test_candidate_change_rejected(self):
        note_id, _ = self.capture('为什么周转资金不足而账面盈利？')
        proposal = self.vault.propose(note_id)
        target = next(iter(proposal['candidate_revisions']))
        path = self.vault.find(target)['path']
        path.write_bytes(path.read_bytes() + b'\nchanged')
        with self.assertRaisesRegex(VaultError, 'Candidate content changed'):
            self.vault.approve(note_id)

    def test_orphan_receipt_recovery_and_idempotency(self):
        note_id, note = self.capture('如何比较峰谷电价与储能投资回报？')
        self.vault.propose(note_id)
        original = note
        receipt_id = self.vault.approve(note_id)
        receipt_path = self.path / 'Receipts' / (receipt_id + '.json')
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        note['path'].write_bytes(write_document(original, original['meta']))
        receipt['status'] = 'pending'
        receipt_path.write_text(json.dumps(receipt, ensure_ascii=False), encoding='utf-8')
        recovered = self.vault.recover()
        self.assertEqual(recovered['replayed_orphaned_receipts'], 1)
        restored = self.vault.find(note_id)
        self.assertEqual(restored['meta']['review_ref'], receipt_id)
        self.assertEqual(len(restored['meta']['related']), len(set(restored['meta']['related'])))
        self.assertEqual(self.vault.recover()['replayed_orphaned_receipts'], 0)

    def test_refuses_other_vault_and_private_remote(self):
        other = Path(self.temp.name) / 'Other'
        other.mkdir()
        with self.assertRaises(VaultError):
            Vault(other)

    def test_remote_gate_refuses_non_synthetic_note_before_any_request(self):
        from services.remote_gate import RemoteGate
        note_id, note = self.capture('Synthetic private example')
        note['meta']['privacy'] = 'private'
        note['path'].write_bytes(write_document(note, note['meta']))
        calls = []
        client = type('Client', (), {'ask': lambda self, *a, **k: calls.append(1) or {'answer': '{}'}})()
        gate = RemoteGate(self.vault)
        with self.assertRaisesRegex(VaultError, 'not synthetic'):
            gate.build(self.vault.find(note_id), self.vault.candidates(note_id), [])
        self.assertEqual(calls, [])

    def test_remote_gate_checks_every_candidate_not_only_the_note(self):
        from services.remote_gate import RemoteGate
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        target = '272b8da7-f6a4-4e96-acb2-869e92df1ade'
        candidate = self.vault.find(target)
        candidate['meta']['privacy'] = 'private'
        candidate['path'].write_bytes(write_document(candidate, candidate['meta']))
        with self.assertRaisesRegex(VaultError, 'candidate is not synthetic'):
            RemoteGate(self.vault).build(self.vault.find(note_id), self.vault.candidates(note_id), [target])

    def test_remote_gate_payload_has_no_paths_or_file_names(self):
        from services.remote_gate import RemoteGate
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        payload, sent = RemoteGate(self.vault).build(self.vault.find(note_id), self.vault.candidates(note_id),
                                                     self.vault.recall('为什么一家店盈利却没钱发工资？', note_id))
        text = json.dumps(payload, ensure_ascii=False)
        for forbidden in ('\\', '.md', 'Knowledge-OS-Lab', 'E:', 'Inbox', 'Notes/'):
            self.assertNotIn(forbidden, text)
        self.assertTrue(all(c['excerpt'] for c in payload['candidates']))

    def test_remote_model_cannot_invent_link_targets(self):
        # F10: an invented target is a contract violation, not silently filtered.
        from services.remote_gate import merge_remote, RecordingClient
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        proposal = self.vault.propose(note_id)
        fake = {'type': 'question', 'statement_kind': 'question', 'domain_ids': ['D07'], 'approved_topic_ids': ['T-0006'],
                'verification': 'unverified',
                'links': [{'target_id': '00000000-0000-4000-8000-000000000000', 'relation': 'related', 'reason': '捏造'},
                          {'target_id': '272b8da7-f6a4-4e96-acb2-869e92df1ade', 'relation': 'example_of', 'reason': '零售案例'}]}
        with self.assertRaisesRegex(VaultError, 'invented a link target'):
            merge_remote(proposal, json.dumps(fake), set(proposal['candidate_revisions']), self.vault.registry)
        p = self.vault.propose(note_id, (RecordingClient(answer=json.dumps(fake)), 'mock'))
        self.assertEqual(p['remote_status'], 'rejected_by_contract')
        self.assertEqual(p['response']['links'][0]['target_id'], '272b8da7-f6a4-4e96-acb2-869e92df1ade')

    def test_remote_model_cannot_raise_verification(self):
        from services.remote_gate import merge_remote
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        proposal = self.vault.propose(note_id)
        fake = {'type': 'question', 'statement_kind': 'question', 'domain_ids': [], 'approved_topic_ids': [],
                'verification': 'supported', 'links': []}
        with self.assertRaises(VaultError):
            merge_remote(proposal, json.dumps(fake), set(proposal['candidate_revisions']), self.vault.registry)

    def test_remote_failure_keeps_local_proposal(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        class Failing:
            def ask(self, *a, **k):
                raise RuntimeError('HTTP 502; upstream')
        proposal = self.vault.propose(note_id, (Failing(), 'mock'))
        self.assertEqual(proposal['remote_status'], 'failed')
        self.assertEqual(proposal['model_id'], 'local-controlled-rules-v1')
        self.assertEqual(proposal['response']['domain_ids'], ['D07'])

    def test_defer_reopen_and_revoke(self):
        note_id, note = self.capture('为什么一家店盈利却没钱发工资？')
        before = note['body']
        proposal = self.vault.propose(note_id)
        self.vault.defer(note_id, proposal['proposal_id'])
        with self.assertRaisesRegex(VaultError, 'Stale proposal|not.*pending'):
            self.vault.approve(note_id, proposal_id=proposal['proposal_id'])
        reopened = self.vault.reopen(note_id)
        self.assertEqual(reopened['proposal_id'], proposal['proposal_id'], 'same content keeps the same id (F02)')
        receipt = self.vault.approve(note_id, proposal_id=reopened['proposal_id'])
        self.assertEqual(self.vault.find(note_id)['meta']['review_ref'], receipt)
        revoke_receipt = self.vault.revoke(note_id, '误批准')
        after = self.vault.find(note_id)
        self.assertEqual(after['body'], before)
        self.assertEqual(after['meta']['ai_status'], 'pending')
        self.assertEqual(after['meta']['related'], [])
        self.assertIsNone(after['meta'].get('review_ref'))
        original = json.loads((self.path / 'Receipts' / (receipt + '.json')).read_text(encoding='utf-8'))
        # F03: history is append-only; the revoke is a separate event, not a rewrite.
        self.assertEqual(original['status'], 'applied')
        revoke_event = json.loads((self.path / 'Receipts' / (revoke_receipt + '.json')).read_text(encoding='utf-8'))
        self.assertEqual(revoke_event['action'], 'revoke')
        self.assertEqual(revoke_event['revokes'], receipt)
        self.assertEqual(self.vault.recover()['replayed_orphaned_receipts'], 0)
        self.assertEqual(self.vault.propose(note_id)['status'], 'pending')

    def test_invalid_ids_and_cli_approval_confirmation(self):
        with self.assertRaises(VaultError):
            self.vault.find('not-a-uuid')
        note_id, _ = self.capture('如何理解现金流？')
        self.vault.propose(note_id)
        self.assertEqual(main(['--vault', str(self.path), 'review', note_id]), 2)

    def test_empty_capture_and_private_publish_guard(self):
        note_id, note = self.capture('临时想到一个紫色风筝的名字叫暮云号。')
        proposal = self.vault.propose(note_id)
        self.assertEqual(proposal['response']['domain_ids'], [])
        self.assertEqual(proposal['response']['links'], [])
        note['meta']['privacy'] = 'private'
        note['path'].write_bytes(write_document(note, note['meta']))
        with self.assertRaisesRegex(VaultError, 'Stale proposal'):
            self.vault.approve(note_id)

    def test_review_is_readable_in_obsidian(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        self.vault.propose(note_id)
        text = (self.path / 'Reviews' / (note_id + '.md')).read_text(encoding='utf-8')
        self.assertIn('现金流', text)
        self.assertIn('候选UUID', text)

    def test_duplicate_approval_and_old_receipt_do_not_overwrite(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        self.vault.propose(note_id)
        receipt_id = self.vault.approve(note_id)
        with self.assertRaisesRegex(VaultError, 'Stale proposal'):
            self.vault.approve(note_id)
        self.assertFalse(self.vault.apply_receipt(receipt_id, expected_status='pending'))
        self.assertEqual(self.vault.find(note_id)['meta']['review_ref'], receipt_id)

    def test_unknown_topic_and_oversized_response_rejected(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        proposal = self.vault.propose(note_id)
        for bad in ({'approved_topic_ids': ['T-9999']},
                    {'approved_topic_ids': ['T-0001','T-0002','T-0003','T-0004','T-0005','T-0006']}):
            proposal['response'].update(bad)
            path = self.path / 'Reviews' / (note_id + '.json')
            path.write_text(json.dumps(proposal, ensure_ascii=False), encoding='utf-8')
            # F02 catches a tampered response before the contract check even runs.
            with self.assertRaisesRegex(VaultError, 'Invalid response topic|identity does not match'):
                self.vault.approve(note_id)
            proposal['response']['approved_topic_ids'] = ['T-0006']

    def test_private_change_stale_without_reproposal(self):
        note_id, note = self.capture('普通输入')
        self.vault.propose(note_id)
        note['meta']['privacy'] = 'private'
        note['path'].write_bytes(write_document(note, note['meta']))
        with self.assertRaisesRegex(VaultError, 'Stale proposal'):
            self.vault.approve(note_id)

    def test_published_note_does_not_get_new_proposal(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        self.vault.propose(note_id)
        receipt_id = self.vault.approve(note_id)
        again = self.vault.propose(note_id)
        self.assertEqual(again['status'], 'already_published')
        self.assertEqual(again['review_ref'], receipt_id)
        with self.assertRaisesRegex(VaultError, 'Stale proposal'):
            self.vault.approve(note_id)

    def test_crash_between_receipt_and_consumed_marker_is_safe(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        self.vault.propose(note_id)
        receipt_id = self.vault.approve(note_id)
        path = self.path / 'Reviews' / (note_id + '.json')
        proposal = json.loads(path.read_text(encoding='utf-8'))
        proposal['status'] = 'pending'
        proposal.pop('receipt_id')
        path.write_text(json.dumps(proposal, ensure_ascii=False), encoding='utf-8')
        with self.assertRaisesRegex(VaultError, 'Stale proposal'):
            self.vault.approve(note_id, proposal_id=proposal['proposal_id'])
        self.assertEqual(self.vault.find(note_id)['meta']['review_ref'], receipt_id)
        self.assertEqual(self.vault.recover()['replayed_orphaned_receipts'], 0)

    def test_approval_binds_the_proposal_that_was_read(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        first = self.vault.propose(note_id)
        with self.assertRaisesRegex(VaultError, 'proposal changed'):
            self.vault.approve(note_id, proposal_id='00000000-0000-4000-8000-000000000000')
        self.vault.approve(note_id, proposal_id=first['proposal_id'])
        self.assertEqual(self.vault.find(note_id)['meta']['ai_status'], 'approved')

    def test_cli_requires_proposal_id_to_approve(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        self.vault.propose(note_id)
        self.assertEqual(main(['--vault', str(self.path), 'review', note_id, '--yes']), 2)

    def test_consumed_proposal_is_not_resurrected(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        self.vault.propose(note_id)
        self.vault.approve(note_id)
        self.assertEqual(self.vault.propose(note_id)['status'], 'already_published')

    def test_recover_isolates_a_stuck_receipt(self):
        stuck, _ = self.capture('为什么一家店盈利却没钱发工资？')
        self.vault.propose(stuck)
        receipt_id = self.vault.approve(stuck)
        note = self.vault.find(stuck)
        note['meta']['review_ref'] = '11111111-1111-4111-8111-111111111111'
        note['path'].write_bytes(write_document(note, note['meta']))
        receipt_path = self.path / 'Receipts' / (receipt_id + '.json')
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        receipt['status'] = 'pending'
        receipt_path.write_text(json.dumps(receipt, ensure_ascii=False), encoding='utf-8')
        good, _ = self.capture('峰谷电价变化会改变储能投资回报吗？')
        self.vault.propose(good)
        self.vault.approve(good)
        result = self.vault.recover()
        self.assertEqual(result['marked_stale'], 1)
        self.assertEqual(result['already_applied'], 1)
        self.assertEqual(json.loads(receipt_path.read_text(encoding='utf-8'))['status'], 'stale')

    def test_F02_same_model_different_output_yields_different_id(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        p1 = self.vault.propose(note_id)
        # Contract-shaped answer (F10): exactly six fields.
        base = {k: p1['response'][k] for k in ('type', 'statement_kind', 'domain_ids', 'approved_topic_ids', 'links', 'verification')}
        class Client:
            answer = dict(base)
            def ask(self, *a, **k):
                return {'answer': json.dumps(Client.answer)}
        one = self.vault.propose(note_id, (Client(), 'mock'))
        Client.answer = dict(base, domain_ids=['D07', 'D05'])
        two = self.vault.propose(note_id, (Client(), 'mock'))
        self.assertEqual(one['remote_status'], 'applied')
        self.assertEqual(two['remote_status'], 'applied')
        self.assertNotEqual(one['proposal_id'], two['proposal_id'])
        self.assertNotEqual(one['content_hash'], two['content_hash'])
        with self.assertRaisesRegex(VaultError, 'proposal changed'):
            self.vault.approve(note_id, proposal_id=one['proposal_id'])

    def test_F02_vocabulary_change_yields_new_id(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        first = self.vault.propose(note_id)
        self.vault.registry['approved_topics'][0]['label'] += '（修订）'
        second = self.vault.propose(note_id)
        self.assertNotEqual(first['proposal_id'], second['proposal_id'])
        self.assertNotEqual(first['vocab_digest'], second['vocab_digest'])

    def test_F02_tampered_content_is_rejected_at_approval(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        p = self.vault.propose(note_id)
        path = self.path / 'Reviews' / (note_id + '.json')
        p['response']['domain_ids'] = ['D12']
        path.write_text(json.dumps(p, ensure_ascii=False), encoding='utf-8')
        with self.assertRaisesRegex(VaultError, 'identity does not match'):
            self.vault.approve(note_id, proposal_id=p['proposal_id'])

    def test_F02_defer_reopen_and_regenerate_keep_identity(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        p = self.vault.propose(note_id)
        self.vault.defer(note_id, p['proposal_id'])
        r = self.vault.reopen(note_id)
        self.assertEqual(r['proposal_id'], p['proposal_id'])
        again = self.vault.propose(note_id)
        self.assertEqual(again['proposal_id'], p['proposal_id'])

    def test_F01_editor_save_in_final_window_is_refused_not_lost(self):
        """The real editor is a separate process. With an OS-level exclusive lock
        held across check->write, a save from another process in that window must
        FAIL rather than overwrite our result. Verified with a real subprocess."""
        from services import vault_core as c
        q = self.path / 'Inbox' / 'race.md'
        q.write_bytes(b'original')
        orig_lock = c._windows_exclusive_lock
        outcome = {}
        def hooked(handle):
            guard = orig_lock(handle)
            code = f"import pathlib; pathlib.Path(r'{q}').write_bytes(b'new editor content')"
            r = subprocess.run([sys.executable, '-c', code], capture_output=True)
            outcome['blocked'] = r.returncode != 0
            return guard
        with patch.object(c, '_windows_exclusive_lock', hooked):
            try:
                c.atomic_write(q, b'approval content', b'original')
            except c.VaultError:
                pass  # a refused approval is acceptable; silent loss is not
        self.assertTrue(outcome.get('blocked'), 'an editor save from another process must be refused while the lock is held')
        self.assertIn(q.read_bytes(), (b'approval content', b'original'), 'original bytes must survive a refused editor save')
        self.assertFalse((q.parent / (q.stem + '.conflict')).exists() and q.read_bytes() == b'')

    def test_F01_editor_write_before_lock_is_refused_and_kept(self):
        from services import vault_core as c
        q = self.path / 'Inbox' / 'race2.md'
        q.write_bytes(b'original')
        orig_lock = c._windows_exclusive_lock
        def hooked(handle):
            # Editor wrote BEFORE we locked; our final check must see it.
            handle.seek(0); handle.write(b'edited while approving'); handle.truncate(); handle.flush()
            return orig_lock(handle)
        with patch.object(c, '_windows_exclusive_lock', hooked):
            with self.assertRaisesRegex(c.VaultError, 'Conflict'):
                c.atomic_write(q, b'approval content', b'original')
        self.assertEqual(q.read_bytes(), b'edited while approving')
        self.assertEqual(len(list((q.parent / (q.stem + '.conflict')).glob('*.md'))), 3)

    def test_F01_clean_write_has_no_conflict_artifacts(self):
        from services import vault_core as c
        q = self.path / 'Inbox' / 'clean.md'
        q.write_bytes(b'a')
        c.atomic_write(q, b'b', b'a')
        self.assertEqual(q.read_bytes(), b'b')
        self.assertFalse((q.parent / (q.stem + '.conflict')).exists())

    def test_F01_candidate_edited_or_deleted_during_approval_is_reported(self):
        from services import vault_core as c
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        p = self.vault.propose(note_id)
        target = next(iter(p['candidate_revisions']))
        tpath = self.vault.find(target)['path']
        orig = c.Vault.apply_receipt
        def hooked(inner, rid, expected_status=None):
            tpath.write_bytes(tpath.read_bytes() + b'\nlate edit')
            return orig(inner, rid, expected_status)
        with patch.object(c.Vault, 'apply_receipt', hooked):
            with self.assertRaises(c.VaultError):
                self.vault.approve(note_id, proposal_id=p['proposal_id'])
        self.assertEqual(self.vault.find(note_id)['meta']['ai_status'], 'pending')
        self.assertIn(b'late edit', tpath.read_bytes())
        # Deleted candidate must also refuse.
        tpath.unlink()
        with self.assertRaises(c.VaultError):
            self.vault.approve(note_id, proposal_id=p['proposal_id'])

    def test_F03_revoke_crash_after_receipt_is_reconciled_by_recover(self):
        from services import vault_core as c
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        p = self.vault.propose(note_id)
        rid = self.vault.approve(note_id, proposal_id=p['proposal_id'])
        real = c.atomic_write
        calls = {'n': 0}
        def crash_after_receipt(path, data, expected=None):
            calls['n'] += 1
            if calls['n'] == 1:
                return real(path, data, expected)   # revoke receipt lands on disk
            raise OSError('simulated crash')         # everything after fails
        with patch.object(c, 'atomic_write', crash_after_receipt):
            with self.assertRaises(OSError):
                self.vault.revoke(note_id, 'undo')
        # The revoke receipt exists but must NOT claim success.
        revokes = [json.loads(q.read_text(encoding='utf-8')) for q in (self.path / 'Receipts').glob('*.json')
                   if json.loads(q.read_text(encoding='utf-8')).get('action') == 'revoke']
        self.assertEqual(len(revokes), 1)
        self.assertEqual(revokes[0]['status'], 'pending')
        self.assertEqual(self.vault.find(note_id)['meta']['ai_status'], 'approved')
        result = self.vault.recover()
        self.assertEqual(result['replayed_orphaned_receipts'], 1)
        self.assertEqual(self.vault.find(note_id)['meta']['ai_status'], 'pending')
        # Idempotent: replay again changes nothing.
        again = self.vault.recover()
        self.assertEqual(again['replayed_orphaned_receipts'], 0)
        status = [json.loads(q.read_text(encoding='utf-8'))['status'] for q in (self.path / 'Receipts').glob('*.json')]
        self.assertIn('applied', status)

    def test_F03_revoke_is_append_only_and_scoped_to_approval_fields(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        p = self.vault.propose(note_id)
        rid = self.vault.approve(note_id, proposal_id=p['proposal_id'])
        original = json.loads((self.path / 'Receipts' / f'{rid}.json').read_text(encoding='utf-8'))
        # The human edits a USER-owned property (not approval-managed): C04 keeps it
        # and still allows the revoke, which only reverts the approval's own fields.
        note = self.vault.find(note_id)
        meta = dict(note['meta']); meta['aliases'] = ['人工补充']
        note['path'].write_bytes(write_document(note, meta))
        self.vault.revoke(note_id, 'undo')
        after_note = self.vault.find(note_id)
        self.assertEqual(after_note['meta']['aliases'], ['人工补充'], 'user property survives revoke')
        self.assertEqual(after_note['meta']['ai_status'], 'pending')
        self.assertIsNone(after_note['meta'].get('review_ref'))
        after = json.loads((self.path / 'Receipts' / f'{rid}.json').read_text(encoding='utf-8'))
        self.assertEqual(after['applied_revision'], original['applied_revision'],
                         'history must never be rewritten')
        self.assertEqual(after['status'], 'applied', 'the original approval event stays immutable')

    def test_F03_revoke_refuses_when_an_approval_field_was_edited(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        p = self.vault.propose(note_id)
        self.vault.approve(note_id, proposal_id=p['proposal_id'])
        note = self.vault.find(note_id)
        meta = dict(note['meta']); meta['domains'] = ['D01']     # approval-managed field
        note['path'].write_bytes(write_document(note, meta))
        with self.assertRaisesRegex(VaultError, 'changed after approval'):
            self.vault.revoke(note_id, 'undo')
        self.assertEqual(self.vault.find(note_id)['meta']['domains'], ['D01'], 'human edit preserved')

    def test_F09_corrupt_and_missing_events_are_isolated(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        p = self.vault.propose(note_id)
        rid = self.vault.approve(note_id, proposal_id=p['proposal_id'])
        # Corrupt receipt placed BEFORE a healthy orphan (sorted order).
        (self.path / 'Receipts' / '00000000-0000-4000-8000-000000000000.json').write_text('{', encoding='utf-8')
        # A second approved note whose source is then deleted.
        n2, _ = self.capture('峰谷电价变化会改变储能投资回报吗？')
        p2 = self.vault.propose(n2)
        r2 = self.vault.approve(n2, proposal_id=p2['proposal_id'])
        receipt2 = json.loads((self.path / 'Receipts' / f'{r2}.json').read_text(encoding='utf-8'))
        receipt2['status'] = 'pending'
        (self.path / 'Receipts' / f'{r2}.json').write_text(json.dumps(receipt2, ensure_ascii=False), encoding='utf-8')
        self.vault.find(n2)['path'].unlink()
        result = self.vault.recover()
        self.assertEqual(len(result['quarantined']), 2, result)
        self.assertEqual(result['already_applied'], 1)
        self.assertTrue(all('JSONDecodeError' in q['reason'] or 'not found' in q['reason'] for q in result['quarantined']))

    def test_F09_corrupt_receipt_does_not_block_healthy_orphan(self):
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        p = self.vault.propose(note_id)
        rid = self.vault.approve(note_id, proposal_id=p['proposal_id'])
        receipt = json.loads((self.path / 'Receipts' / f'{rid}.json').read_text(encoding='utf-8'))
        receipt['status'] = 'pending'
        (self.path / 'Receipts' / f'{rid}.json').write_text(json.dumps(receipt, ensure_ascii=False), encoding='utf-8')
        (self.path / 'Receipts' / '00000000-0000-4000-8000-000000000000.json').write_text('not json', encoding='utf-8')
        result = self.vault.recover()
        # Crash between apply and mark is reconciled as already applied, not replayed.
        self.assertEqual(result['already_applied'], 1)
        self.assertEqual(result['replayed_orphaned_receipts'], 0)
        self.assertEqual(len(result['quarantined']), 1)
        self.assertEqual(json.loads((self.path / 'Receipts' / f'{rid}.json').read_text(encoding='utf-8'))['status'], 'applied')
        self.assertEqual(self.vault.find(note_id)['meta']['review_ref'], rid)

    def _fresh(self, name=None):
        name = name or ('fresh-' + uuid.uuid4().hex[:6])
        base = Path(self.temp.name) / name
        base.mkdir()
        p = base / 'Knowledge-OS-Lab'
        shutil.copytree('vault-lab-template', p)
        return p

    def test_F04_same_name_outside_allowed_roots_is_refused(self):
        outside = Path(tempfile.gettempdir()) / ('kos-outside-' + uuid.uuid4().hex[:8])
        outside.mkdir()
        try:
            p = outside / 'Knowledge-OS-Lab'
            shutil.copytree('vault-lab-template', p)
            with self.assertRaisesRegex(VaultError, 'allowed experiment root'):
                Vault(p)
        finally:
            shutil.rmtree(outside, ignore_errors=True)

    def test_F04_missing_or_forged_marker_is_refused(self):
        p = self._fresh()
        (p / 'System' / 'EXPERIMENT.json').unlink()
        with self.assertRaisesRegex(VaultError, 'marker missing'):
            Vault(p)
        (p / 'System' / 'EXPERIMENT.json').write_text('{"name":"Knowledge-OS-Lab","synthetic_only":false}', encoding='utf-8')
        with self.assertRaisesRegex(VaultError, 'synthetic'):
            Vault(p)

    def _link_named_lab(self, maker):
        """Build outer/Knowledge-OS-Lab as a link (symlink or junction) to a real lab."""
        p = self._fresh()
        outer = Path(self.temp.name) / ('outer-' + uuid.uuid4().hex[:6]); outer.mkdir()
        link = outer / 'Knowledge-OS-Lab'
        maker(link, p)
        return link, outer

    def test_F04_root_symlink_is_refused_before_resolve(self):
        link, outer = self._link_named_lab(lambda l, p: l.symlink_to(p, target_is_directory=True))
        try:
            with self.assertRaisesRegex(VaultError, 'link/junction'):
                Vault(link)
        finally:
            link.unlink(); outer.rmdir()

    def test_F04_root_junction_is_refused(self):
        def mk(l, p):
            r = subprocess.run(['cmd', '/c', 'mklink', '/J', str(l), str(p)], capture_output=True)
            if r.returncode != 0:
                raise unittest.SkipTest('mklink /J unavailable')
        link, outer = self._link_named_lab(mk)
        try:
            with self.assertRaisesRegex(VaultError, 'link/junction'):
                Vault(link)
        finally:
            subprocess.run(['cmd', '/c', 'rmdir', str(link)], capture_output=True); outer.rmdir()

    def test_F04_single_file_symlink_in_candidates_is_refused(self):
        v = Vault(self.path)
        outside = Path(self.temp.name) / 'outside.md'
        original = next((self.path / 'Notes').glob('*.md'))
        outside.write_bytes(original.read_bytes())
        original.unlink()
        try:
            original.symlink_to(outside)
            with self.assertRaisesRegex(VaultError, 'link/junction'):
                v.candidates()
        finally:
            original.unlink(missing_ok=True)

    def test_F04_directory_symlink_is_refused(self):
        v = Vault(self.path)
        (self.path / 'Notes').rename(self.path / 'NotesReal')
        try:
            (self.path / 'Notes').symlink_to(self.path / 'NotesReal', target_is_directory=True)
            with self.assertRaisesRegex(VaultError, 'link/junction'):
                v.candidates()
        finally:
            (self.path / 'Notes').unlink()
            (self.path / 'NotesReal').rename(self.path / 'Notes')

    def test_F04_taxonomy_symlink_is_refused(self):
        p = self._fresh()
        real = p / 'System' / 'taxonomy.json'
        outside = Path(self.temp.name) / 'tax.json'
        outside.write_bytes(real.read_bytes())
        real.unlink()
        real.symlink_to(outside)
        with self.assertRaisesRegex(VaultError, 'link/junction'):
            Vault(p)

    def test_F04_link_created_after_construction_is_refused(self):
        v = Vault(self.path)
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        target = self.path / 'Inbox' / f'{note_id}.md'
        outside = Path(self.temp.name) / 'swapped.md'
        outside.write_bytes(target.read_bytes())
        target.unlink()
        target.symlink_to(outside)
        with self.assertRaisesRegex(VaultError, 'link/junction'):
            v.find(note_id)

    def test_F04_path_traversal_and_absolute_are_refused(self):
        v = Vault(self.path)
        for bad in ('../x.md', 'Notes/../../x.md', str(Path(self.temp.name) / 'abs.md')):
            with self.assertRaises(VaultError):
                v.path(bad)

    def test_F05_register_plain_markdown_is_idempotent_and_keeps_bytes(self):
        p = self.path / 'Inbox' / '我的灵感.md'
        body = b'\xef\xbb\xbf# \xe6\xa0\x87\xe9\xa2\x98\r\n\r\nplain native capture\r\n'
        p.write_bytes(body)   # BOM + CRLF, no frontmatter at all
        first = self.vault.register('Inbox/我的灵感.md', privacy='synthetic')
        self.assertEqual(first['status'], 'registered')
        note = self.vault.find(first['note_id'])
        self.assertTrue(note['body'].endswith(b'plain native capture\r\n'))
        self.assertTrue(p.name == '我的灵感.md', 'user file name must be kept')
        second = self.vault.register('Inbox/我的灵感.md', privacy='synthetic')
        self.assertEqual(second['status'], 'already_registered')
        self.assertEqual(second['note_id'], first['note_id'])
        # The registered note enters the normal proposal/approval pipeline.
        proposal = self.vault.propose(first['note_id'])
        self.vault.approve(first['note_id'], proposal_id=proposal['proposal_id'])
        self.assertEqual(self.vault.find(first['note_id'])['meta']['ai_status'], 'approved')

    def test_F05_register_obsidian_properties_output(self):
        # What Obsidian Properties writes: bare scalars, inline list, quoted strings.
        p = self.path / 'Inbox' / 'native.md'
        p.write_text('---\ntags:\n  - a\n  - b\naliases: []\ntype: idea\n---\nbody\n', encoding='utf-8')
        r = self.vault.register('Inbox/native.md')
        note = self.vault.find(r['note_id'])
        self.assertEqual(note['unknown'], {'tags': ['a', 'b']}, 'unknown props preserved')
        self.assertIn(b'body', note['body'])
        # Round-trip keeps the unknown block list.
        meta = dict(note['meta']); meta['type'] = 'question'
        data = write_document(note, meta)
        self.assertIn(b'tags:', data)

    def test_F06_bare_scalars_quoted_lists_bom_crlf(self):
        p = self.path / 'Inbox' / 'yaml.md'
        p.write_bytes(b'\xef\xbb\xbf---\r\ntype: idea\r\ndomains: ["D07"]\r\ntopics: []\r\naliases: [\xe7\x8e\xb0\xe9\x87\x91]\r\n'
                      b'id: "11111111-1111-4111-8111-111111111111"\r\nschema_version: 1\r\ncreated: "2026-11-27T00:00:00Z"\r\n'
                      b'source_kind: synthetic\r\nverification: unverified\r\nunderstanding: not_assessed\r\nai_status: pending\r\nprivacy: synthetic\r\n---\r\nbody\r\n')
        note = self.vault.find('11111111-1111-4111-8111-111111111111')
        self.assertEqual(note['meta']['type'], 'idea')
        self.assertEqual(note['meta']['domains'], ['D07'])
        self.assertEqual(note['meta']['aliases'], ['现金'])
        self.assertTrue(note['body'].endswith(b'body\r\n'))

    def test_F06_rename_and_move_keep_identity(self):
        note_id, _ = self.capture('hello', )
        new = self.path / 'Inbox' / 'Readable Name.md'
        self.vault.find(note_id)['path'].rename(new)
        self.assertEqual(self.vault.find(note_id)['meta']['id'], note_id)
        moved = self.path / 'Notes' / 'Moved.md'
        new.rename(moved)
        self.assertEqual(self.vault.find(note_id)['meta']['id'], note_id)
        moved.rename(self.path / 'Notes' / 'readable name.md')   # case-only collision on Windows
        self.assertEqual(self.vault.find(note_id)['meta']['id'], note_id)

    def test_F06_duplicate_id_and_case_collision_are_refused(self):
        a, _ = self.capture('first'); b, _ = self.capture('second')
        pa, pb = self.vault.find(a)['path'], self.vault.find(b)['path']
        pb.write_bytes(pa.read_bytes())
        with self.assertRaisesRegex(VaultError, 'Duplicate note ID'):
            self.vault.find(a)
        nb = read_note_bytes(pb.read_bytes(), pb)
        pb.write_bytes(write_document(nb, dict(nb['meta'], id=b)))
        self.assertEqual(self.vault.find(a)['meta']['id'], a)
        # Case-only collisions cannot exist on default NTFS; verify the detector directly.
        from services.vault_core import register_filename
        seen = {'dup.md': 'Dup.md'}
        with self.assertRaisesRegex(VaultError, 'Case-only'):
            register_filename(seen, 'dup.md')

    def test_F06_anchors_and_duplicates_rejected(self):
        p = self.path / 'Inbox' / 'bad.md'
        p.write_text('---\nid: &x 1\nother: *x\n---\n', encoding='utf-8')
        with self.assertRaisesRegex(VaultError, 'anchors'):
            read_note_bytes(p.read_bytes(), p)
        p.write_text('---\nid: a\nid: b\n---\n', encoding='utf-8')
        with self.assertRaisesRegex(VaultError, 'Duplicate'):
            read_note_bytes(p.read_bytes(), p)

    def test_F07_model_fields_render_as_plain_text(self):
        from services.vault_core import plain_text
        hostile = ('![x](https://evil.invalid/t) [l](javascript:alert(1)) <img src=x onerror=1> '
                   '[[abc|def]] `code` **b**\nline2')
        out = plain_text(hostile)
        for forbidden in ('![', '](http', 'javascript:', '<img', 'onerror', '[[', '`', '\n'):
            self.assertNotIn(forbidden, out)
        self.assertIn('l', out)          # link text survives as text
        # Through the real review page.
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        p = self.vault.propose(note_id)
        p['response']['suggested_title'] = '![remote](https://example.invalid/track)'
        p['response']['links'][0]['reason'] = '<script>x</script> reason'
        (self.path / 'Reviews' / f'{note_id}.json').write_text(json.dumps(p, ensure_ascii=False), encoding='utf-8')
        page = self.vault.review_markdown(note_id)
        self.assertNotIn('![remote]', page)
        self.assertNotIn('<script>', page)
        self.assertIn('reason', page)
        self.assertIn(self.vault.link_for('272b8da7-f6a4-4e96-acb2-869e92df1ade'), page,
                      'candidate link stays openable via its real vault path (R4)')

    def test_F08_note_with_personal_source_kind_is_refused(self):
        from services.remote_gate import RemoteGate, RecordingClient, ask_remote
        note_id, note = self.capture('D:/private/example.txt')
        note['meta']['source_kind'] = 'personal'
        note['path'].write_bytes(write_document(note, note['meta']))
        client = RecordingClient(answer='{}')
        with self.assertRaisesRegex(VaultError, 'source_kind'):
            RemoteGate(self.vault).build(self.vault.find(note_id), {}, [])
        self.assertEqual(client.prompts, [])

    def test_F08_path_detector_covers_all_forms(self):
        from services.remote_gate import looks_like_path
        for s in ('C:\\x\\y', 'D:/x/y', '\\\\server\\share\\f', '/Users/me/f', '/home/u/f', 'file:///etc/p'):
            self.assertTrue(looks_like_path(s), s)
        for s in ('plain text', 'see section 3:4', 'a/b/c', '1/2'):
            self.assertFalse(looks_like_path(s), s)

    def test_F08_refusal_paths_make_zero_requests(self):
        from services.remote_gate import RemoteGate, RecordingClient
        cases = []
        # non-synthetic note
        n1, note1 = self.capture('x', ); note1['meta']['privacy'] = 'private'
        note1['path'].write_bytes(write_document(note1, note1['meta'])); cases.append(n1)
        # candidate non-synthetic
        n2, _ = self.capture('为什么一家店盈利却没钱发工资？')
        t = self.vault.find('272b8da7-f6a4-4e96-acb2-869e92df1ade'); t['meta']['source_kind'] = 'personal'
        t['path'].write_bytes(write_document(t, t['meta'])); cases.append(n2)
        for nid in cases:
            client = RecordingClient(answer='{}')
            with self.assertRaises(VaultError):
                self.vault.propose(nid, (client, 'mock'))
            self.assertEqual(client.prompts, [])

    def test_F10_contract_is_in_the_actual_prompt(self):
        from services.remote_gate import RemoteGate, RecordingClient, ask_remote
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        client = RecordingClient(answer='{}')
        self.vault.propose(note_id, (client, 'mock'))
        self.assertEqual(len(client.prompts), 1)
        prompt = client.prompts[0]['prompt']
        for token in ('"type"', '"statement_kind"', '"domain_ids"', '"approved_topic_ids"', '"links"', '"verification"',
                      'target_id', 'unverified', 'example_of'):
            self.assertIn(token, prompt)

    def test_F10_invalid_answers_degrade_with_reason(self):
        from services.remote_gate import RecordingClient
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        good = {'type': 'question', 'statement_kind': 'question', 'domain_ids': ['D07'], 'approved_topic_ids': ['T-0006'],
                'links': [], 'verification': 'unverified'}
        target = '272b8da7-f6a4-4e96-acb2-869e92df1ade'
        bad_cases = {
            'array': '[1,2]', 'null': 'null', 'truncated': '{"type": "question"',
            'unknown_field': json.dumps(dict(good, extra=1)),
            'wrong_type': json.dumps(dict(good, domain_ids='D07')),
            'null_field': json.dumps(dict(good, links=None)),
            'verification_raise': json.dumps(dict(good, verification='supported')),
            'invented_link': json.dumps(dict(good, links=[{'target_id': '00000000-0000-4000-8000-000000000000', 'relation': 'related', 'reason': 'x'}])),
            'dup_link': json.dumps(dict(good, links=[{'target_id': target, 'relation': 'related', 'reason': 'x'}, {'target_id': target, 'relation': 'related', 'reason': 'y'}])),
            'bad_relation': json.dumps(dict(good, links=[{'target_id': target, 'relation': 'proves', 'reason': 'x'}])),
        }
        for name, text in bad_cases.items():
            p = self.vault.propose(note_id, (RecordingClient(answer=text), 'mock'))
            self.assertEqual(p['remote_status'], 'rejected_by_contract', name)
            self.assertTrue(p.get('remote_error'), name)
            self.assertEqual(p['response']['domain_ids'], ['D07'], name)   # local fallback kept
            self.assertEqual(p['model_id'], 'local-controlled-rules-v1', name)
        # Good answer is applied and attributed to the model.
        p = self.vault.propose(note_id, (RecordingClient(answer=json.dumps(dict(good, links=[{'target_id': target, 'relation': 'example_of', 'reason': 'ok'}]))), 'mock'))
        self.assertEqual(p['remote_status'], 'applied')
        self.assertEqual(p['model_id'], 'mock')
        self.assertEqual(p['response']['links'][0]['relation'], 'example_of')

    def test_init_never_overwrites(self):
        self.assertEqual(main(['--vault', str(self.path), 'init']), 2)


if __name__ == '__main__':
    unittest.main()
