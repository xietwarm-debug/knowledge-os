import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from services.vault_core import Vault, VaultError, read_note, sha, write_document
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
        self.assertEqual(len(list((self.path / 'World').glob('D*.md'))), 12)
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

    def test_remote_model_can_only_narrow_local_candidates(self):
        from services.remote_gate import merge_remote
        note_id, _ = self.capture('为什么一家店盈利却没钱发工资？')
        proposal = self.vault.propose(note_id)
        fake = {'type': 'question', 'statement_kind': 'question', 'domain_ids': ['D07'], 'approved_topic_ids': ['T-0006'],
                'verification': 'unverified',
                'links': [{'target_id': '00000000-0000-4000-8000-000000000000', 'relation': 'related', 'reason': '捏造'},
                          {'target_id': '272b8da7-f6a4-4e96-acb2-869e92df1ade', 'relation': 'example_of', 'reason': '零售案例'}]}
        merged = merge_remote(proposal, json.dumps(fake), set(proposal['candidate_revisions']), self.vault.registry)
        self.assertEqual([l['target_id'] for l in merged['links']], ['272b8da7-f6a4-4e96-acb2-869e92df1ade'])
        self.assertEqual(merged['domain_ids'], ['D07'])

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
        self.assertNotEqual(reopened['proposal_id'], proposal['proposal_id'])
        receipt = self.vault.approve(note_id, proposal_id=reopened['proposal_id'])
        self.assertEqual(self.vault.find(note_id)['meta']['review_ref'], receipt)
        revoke_receipt = self.vault.revoke(note_id, '误批准')
        after = self.vault.find(note_id)
        self.assertEqual(after['body'], before)
        self.assertEqual(after['meta']['ai_status'], 'pending')
        self.assertEqual(after['meta']['related'], [])
        self.assertIsNone(after['meta'].get('review_ref'))
        original = json.loads((self.path / 'Receipts' / (receipt + '.json')).read_text(encoding='utf-8'))
        self.assertEqual(original['status'], 'revoked')
        self.assertEqual(original['revoked_by'], revoke_receipt)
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
            with self.assertRaisesRegex(VaultError, 'Invalid response topic'):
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

    def test_init_never_overwrites(self):
        self.assertEqual(main(['--vault', str(self.path), 'init']), 2)


if __name__ == '__main__':
    unittest.main()
