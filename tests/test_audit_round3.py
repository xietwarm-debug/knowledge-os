"""Round-3 audit regressions (C01-C04 plus recovery-entry hardening).

Each case reproduces docs/audit/astra_round3_tests.py against 9d57445, then
asserts the required safe behaviour. Assertions name the exact expected state
of note / receipt / active journal / archive; no "contains a key" shortcuts.
"""
import json
import shutil
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

import unittest

from services import vault_core as c
from services.vault_core import (Vault, VaultError, Journal, read_note_bytes, sha,
                                 write_document)

ROOT = Path(__file__).resolve().parents[1]


class Round3Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.path = Path(self.temp.name) / 'Knowledge-OS-Lab'
        shutil.copytree(ROOT / 'vault-lab-template', self.path)
        self.vault = Vault(self.path)

    def tearDown(self):
        self.temp.cleanup()

    # -- helpers -------------------------------------------------------
    def approved_or_pending_note(self, text='现金流 original'):
        nid = self.vault.capture(text, 'synthetic')
        pr = self.vault.propose(nid)
        return nid, pr, self.vault.find(nid)

    def interrupt_before_note_write(self, nid, pr, note):
        """Journal is durable; the note write is refused."""
        real = c.atomic_write
        def fail(path, data, expected=None):
            if Path(path) == note['path']:
                raise OSError('interrupted before note write')
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', fail):
            try:
                self.vault.approve(nid, proposal_id=pr['proposal_id'])
            except OSError:
                pass

    def active_journals(self):
        d = self.path / 'System' / 'journal'
        return sorted(p.name for p in d.glob('*.json')) if d.exists() else []

    def archived_journals(self):
        d = self.path / 'System' / 'journal' / 'archive'
        return sorted(p.name for p in d.rglob('*.json')) if d.exists() else []

    def conflicts(self):
        d = self.path / 'System' / 'conflicts'
        return sorted(p.name for p in d.iterdir()) if d.exists() else []

    def receipts(self):
        out = {}
        for p in (self.path / 'Receipts').glob('*.json'):
            try:
                r = json.loads(p.read_text(encoding='utf-8'))
                out[r['receipt_id']] = r.get('status')
            except ValueError:
                out[p.name] = 'corrupt'
        return out

    def snapshot(self, nid):
        """State of note / receipts / journals / archive, tolerant of unparseable notes."""
        note_path = self.path / 'Inbox' / f'{nid}.md'
        raw = note_path.read_bytes() if note_path.exists() else None
        meta = None
        if raw is not None:
            try:
                meta = read_note_bytes(raw, note_path)['meta']
            except VaultError:
                meta = None
        return {'note_sha': sha(raw) if raw is not None else None,
                'note_len': len(raw) if raw is not None else None,
                'parsed': meta is not None,
                'ai_status': meta['ai_status'] if meta else None,
                'review_ref': meta.get('review_ref') if meta else None,
                'related': meta.get('related') if meta else None,
                'receipts': self.receipts(),
                'active_journals': self.active_journals(),
                'archived_journals': self.archived_journals(),
                'conflicts': self.conflicts()}


class C01UnknownVersionTests(Round3Base):
    """An unknown third version must never be overwritten."""

    def stored_versions(self, entry):
        """Every byte blob preserved in a conflict bundle, keyed by SHA."""
        return {sha(p.read_bytes()): p.read_bytes() for p in entry.rglob('*.bin')}

    def bundle_entry(self):
        root = self.path / 'System' / 'conflicts'
        (entry,) = list(root.iterdir())
        return entry

    def test_C01_user_appended_edit_is_preserved_and_conflicted(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        self.assertEqual(len(self.active_journals()), 1, 'journal must be durable')
        edited = note['bytes'] + b'\nNEW USER EDIT'
        note['path'].write_bytes(edited)
        before_sha = sha(edited)
        result = self.vault.recover()
        # Nothing may overwrite the user's version.
        self.assertEqual(note['path'].read_bytes(), edited, 'user edit must survive byte-for-byte')
        self.assertEqual(sha(note['path'].read_bytes()), before_sha)
        self.assertEqual(result['conflicts'], 1, result)
        self.assertEqual(result['recovered_from_journal'], 0)
        # All three versions are recoverable from the conflict bundle.
        entry = self.bundle_entry()
        versions = self.stored_versions(entry)
        self.assertIn(before_sha, versions, 'the user version is preserved')
        self.assertIn(sha(note['bytes']), versions, 'the original version is preserved')
        meta = json.loads((entry / 'meta.json').read_text(encoding='utf-8'))
        self.assertEqual(meta['note_id'], nid)
        self.assertEqual(meta['current_sha'], before_sha)
        self.assertIn('intended', {o['role'] for o in meta['observations']})
        # Note must not have been published as approved.
        self.assertNotEqual(self.vault.find(nid)['meta']['ai_status'], 'approved')

    def test_C01_property_edit_forming_valid_version_is_preserved(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        meta = dict(note['meta'])
        meta['understanding'] = 'can_explain'
        meta['aliases'] = ['用户新别名']
        edited = write_document(note, meta)
        note['path'].write_bytes(edited)
        self.vault.recover()
        self.assertEqual(note['path'].read_bytes(), edited, 'a complete valid user version must be preserved')
        self.assertEqual(self.vault.find(nid)['meta']['understanding'], 'can_explain')

    def test_C01_truncated_to_zero_preserves_original(self):
        nid, pr, note = self.approved_or_pending_note()
        original = note['bytes']
        self.interrupt_before_note_write(nid, pr, note)
        note['path'].write_bytes(b'')
        result = self.vault.recover()
        # D01: an emptied file is an unknown version, not proof of a half write.
        self.assertEqual(result['conflicts'], 1, result)
        self.assertEqual(note['path'].read_bytes(), b'', 'the emptied file stays as the human left it')
        versions = self.stored_versions(self.bundle_entry())
        self.assertEqual(versions[sha(original)], original, 'the original is recoverable byte-exactly')

    def test_C01_half_write_prefix_preserves_original(self):
        nid, pr, note = self.approved_or_pending_note()
        original = note['bytes']
        self.interrupt_before_note_write(nid, pr, note)
        journal = Journal.load(next((self.path / 'System' / 'journal').glob('*.json')))
        new = journal['new']
        note['path'].write_bytes(new[:12])
        result = self.vault.recover()
        self.assertEqual(result['conflicts'], 1, result)
        self.assertEqual(note['path'].read_bytes(), new[:12], 'a byte prefix is not auto-repaired')
        versions = self.stored_versions(self.bundle_entry())
        self.assertEqual(versions[sha(original)], original, 'the original is recoverable byte-exactly')

    def test_C01_delete_then_recreate_is_conflict_not_overwrite(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        note['path'].unlink()
        recreated = note['bytes'].replace(b'original', b'recreated-by-user')
        note['path'].write_bytes(recreated)
        result = self.vault.recover()
        self.assertEqual(note['path'].read_bytes(), recreated, 'recreated file must be preserved')
        self.assertEqual(result['conflicts'], 1, result)

    def test_C01_second_edit_during_conflict_is_preserved(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        note['path'].write_bytes(note['bytes'] + b'\nEDIT ONE')
        self.vault.recover()
        second = note['path'].read_bytes() + b'\nEDIT TWO'
        note['path'].write_bytes(second)
        self.vault.recover()
        self.assertEqual(note['path'].read_bytes(), second, 'further edits stay untouched')
        self.assertNotEqual(self.vault.find(nid)['meta']['ai_status'], 'approved')


class C02ReplayGateTests(Round3Base):
    """A not-yet-effective journal must pass the full approval gate before publishing."""

    def test_C02_deleted_candidate_and_changed_vocab_block_publishing(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        target = next(iter(pr['candidate_revisions']))
        self.vault.find(target)['path'].unlink()
        tax = self.path / 'System' / 'taxonomy.json'
        obj = json.loads(tax.read_text(encoding='utf-8'))
        obj['domains'][0]['label'] = 'changed'
        tax.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
        result = self.vault.recover()
        after = self.vault.find(nid)
        self.assertEqual(after['meta']['ai_status'], 'pending', 'must not become approved')
        self.assertFalse(after['meta'].get('related'), 'no link to a deleted candidate may be published')
        self.assertIsNone(after['meta'].get('review_ref'))
        self.assertEqual(result['journals_reapplied'], 0, result)
        statuses = set(self.receipts().values())
        self.assertIn('stale', statuses, 'the receipt must record that it was not applied')

    def test_C02_receipt_missing_is_not_reported_as_success(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        for p in (self.path / 'Receipts').glob('*.json'):
            p.unlink()
        result = self.vault.recover()
        self.assertEqual(result['journals_reapplied'], 0, result)
        self.assertEqual(result['journals_completed'], 0, result)
        self.assertGreaterEqual(len(result['quarantined']) + result['conflicts'], 1, result)
        self.assertEqual(self.vault.find(nid)['meta']['ai_status'], 'pending')

    def test_C02_corrupt_receipt_is_quarantined_not_published(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        for p in (self.path / 'Receipts').glob('*.json'):
            p.write_text('{', encoding='utf-8')
        result = self.vault.recover()
        self.assertEqual(result['journals_reapplied'], 0, result)
        self.assertGreaterEqual(len(result['quarantined']) + result['conflicts'], 1, result)
        self.assertEqual(self.vault.find(nid)['meta']['ai_status'], 'pending')

    def test_C02_healthy_journal_still_publishes(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        result = self.vault.recover()
        after = self.vault.find(nid)
        self.assertEqual(after['meta']['ai_status'], 'approved')
        self.assertEqual(result['journals_reapplied'], 1, result)
        self.assertEqual(len(after['meta']['related']), 1)
        self.assertEqual(set(self.receipts().values()), {'applied'})
        self.assertEqual(self.active_journals(), [])

    def test_C02_revoked_approval_blocks_replay(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        rid = next(iter(self.receipts()))
        rp = self.path / 'Receipts' / f'{rid}.json'
        receipt = json.loads(rp.read_text(encoding='utf-8'))
        receipt['status'] = 'revoked'
        rp.write_text(json.dumps(receipt, ensure_ascii=False), encoding='utf-8')
        result = self.vault.recover()
        self.assertEqual(result['journals_reapplied'], 0, result)
        self.assertEqual(self.vault.find(nid)['meta']['ai_status'], 'pending')


class C03IdempotenceTests(Round3Base):
    """Archived journals are history, never replayable."""

    def test_C03_three_consecutive_recovers_do_not_change_business_state(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        note['path'].write_bytes(b'broken')          # force a conflict, which archives
        first = self.vault.recover()
        self.assertEqual(first['conflicts'], 1, first)
        snap1 = self.snapshot(nid)
        second = self.vault.recover()
        snap2 = self.snapshot(nid)
        third = self.vault.recover()
        snap3 = self.snapshot(nid)
        self.assertEqual(snap1, snap2, 'second recover must not change business state')
        self.assertEqual(snap2, snap3, 'third recover must not change business state')
        self.assertEqual(second['journals_reapplied'], 0, second)
        self.assertEqual(third['journals_reapplied'], 0, third)
        self.assertEqual(self.active_journals(), [], 'active journal directory must stay empty')
        self.assertEqual(len(self.archived_journals()), 1, 'the archived journal stays as history')

    def test_C03_stale_receipt_is_never_republished(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        # Make the target disappear so the pending journal cannot publish.
        target = next(iter(pr['candidate_revisions']))
        self.vault.find(target)['path'].unlink()
        self.vault.recover()
        snap = self.snapshot(nid)
        for _ in range(3):
            self.vault.recover()
            self.assertEqual(self.snapshot(nid), snap, 'no replay of a stale transaction')

    def test_C03_archive_directory_is_not_globbed_as_active(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        note['path'].write_bytes(b'conflict content')
        self.vault.recover()
        active = self.path / 'System' / 'journal'
        self.assertEqual(sorted(p.name for p in active.glob('*.json')), [])
        self.assertEqual(len(list(active.rglob('*.json'))), 1, 'archive lives below, not beside')


class C04RelinkRevokeTests(Round3Base):
    """relink must not launder later human edits into the approval baseline."""

    def test_C04_manual_domains_edit_survives_relink_and_revoke(self):
        nid, pr, note = self.approved_or_pending_note()
        self.vault.approve(nid, proposal_id=pr['proposal_id'])
        # Human reclassifies after approval.
        cur = self.vault.find(nid)
        meta = dict(cur['meta']); meta['domains'] = ['D01']
        cur['path'].write_bytes(write_document(cur, meta))
        # Candidate is renamed, then links are repaired.
        target = next(iter(pr['candidate_revisions']))
        tpath = self.vault.find(target)['path']
        tpath.rename(tpath.parent / 'Renamed Concept.md')
        self.vault.relink()
        self.assertEqual(self.vault.find(nid)['meta']['domains'], ['D01'], 'relink must not wipe a human edit')
        # Revoke must either preserve D01 or refuse explicitly.
        try:
            self.vault.revoke(nid, 'undo')
            revoked = True
        except VaultError as exc:
            revoked = False
            self.assertIn('changed after approval', str(exc))
        after = self.vault.find(nid)
        self.assertEqual(after['meta']['domains'], ['D01'], 'human classification must never be lost')
        if revoked:
            self.assertEqual(after['meta']['ai_status'], 'pending')

    def test_C04_clean_relink_then_revoke_still_works(self):
        nid, pr, note = self.approved_or_pending_note()
        self.vault.approve(nid, proposal_id=pr['proposal_id'])
        target = next(iter(pr['candidate_revisions']))
        tpath = self.vault.find(target)['path']
        tpath.rename(tpath.parent / 'Renamed Clean.md')
        self.vault.relink()
        link = self.vault.find(nid)['meta']['related'][0]
        self.assertIn('Renamed Clean', link)
        self.vault.revoke(nid, 'undo')
        after = self.vault.find(nid)
        self.assertEqual(after['meta']['ai_status'], 'pending')
        self.assertEqual(after['meta']['related'], [])
        self.assertIsNone(after['meta'].get('review_ref'))

    def test_C04_relink_keeps_approval_baseline(self):
        nid, pr, note = self.approved_or_pending_note()
        rid = self.vault.approve(nid, proposal_id=pr['proposal_id'])
        rp = self.path / 'Receipts' / f'{rid}.json'
        before = json.loads(rp.read_text(encoding='utf-8'))
        target = next(iter(pr['candidate_revisions']))
        self.vault.find(target)['path'].rename(self.path / 'Notes' / 'Moved.md')
        self.vault.relink()
        after = json.loads(rp.read_text(encoding='utf-8'))
        self.assertEqual(after.get('applied_revision'), before.get('applied_revision'),
                         'relink must not rewrite the approval baseline')
        self.assertTrue(after.get('relink_history'), 'relink records its own history')


class AdditionalDefectTests(Round3Base):
    """D01: a revoked note could never be proposed again (found while building evidence)."""

    def test_D01_revoke_then_repropose_yields_an_approvable_pending_proposal(self):
        nid, pr, note = self.approved_or_pending_note()
        self.vault.approve(nid, proposal_id=pr['proposal_id'])
        self.vault.revoke(nid, 'undo')
        again = self.vault.propose(nid)
        self.assertEqual(again['status'], 'pending', 'a revoked note must be reviewable again')
        self.assertIsNotNone(again['proposal_id'], 'a real proposal must be generated')
        rid = self.vault.approve(nid, proposal_id=again['proposal_id'])
        self.assertEqual(self.vault.find(nid)['meta']['ai_status'], 'approved')
        self.assertEqual(json.loads((self.path / 'Receipts' / f'{rid}.json')
                                    .read_text(encoding='utf-8'))['status'], 'applied')


class RecoveryEntryHardeningTests(Round3Base):
    """Journals are untrusted persistent input."""

    def _journal_file(self):
        return next((self.path / 'System' / 'journal').glob('*.json'))

    def test_path_traversal_in_journal_is_quarantined(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        escape_name = f'outside-{uuid.uuid4().hex[:8]}.md'
        jp = self._journal_file()
        obj = json.loads(jp.read_text(encoding='utf-8'))
        obj['note_relpath'] = '../../' + escape_name
        jp.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
        result = self.vault.recover()
        self.assertGreaterEqual(len(result['quarantined']) + result['conflicts'], 1, result)
        # Nothing may be written outside the vault at any level.
        for candidate in (ROOT / escape_name, Path(self.temp.name) / escape_name):
            self.assertFalse(candidate.exists(), f'{candidate} must not be created')
        self.assertEqual(note['path'].read_bytes(), note['bytes'], 'note untouched')

    def test_absolute_path_in_journal_is_quarantined(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        jp = self._journal_file()
        obj = json.loads(jp.read_text(encoding='utf-8'))
        obj['note_relpath'] = str(Path(self.temp.name) / 'abs.md')
        jp.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
        result = self.vault.recover()
        self.assertGreaterEqual(len(result['quarantined']) + result['conflicts'], 1, result)

    def test_note_id_mismatch_is_quarantined(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        jp = self._journal_file()
        obj = json.loads(jp.read_text(encoding='utf-8'))
        obj['note_id'] = str(uuid.uuid4())
        jp.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
        result = self.vault.recover()
        self.assertGreaterEqual(len(result['quarantined']) + result['conflicts'], 1, result)
        self.assertEqual(self.vault.find(nid)['meta']['ai_status'], 'pending')

    def test_tampered_payload_breaks_sha_binding(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        jp = self._journal_file()
        obj = json.loads(jp.read_text(encoding='utf-8'))
        obj['new_b64'] = c.base64.b64encode(b'tampered').decode('ascii')   # sha no longer matches
        jp.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
        result = self.vault.recover()
        self.assertGreaterEqual(len(result['quarantined']) + result['conflicts'], 1, result)
        self.assertNotEqual(self.vault.find(nid)['meta']['ai_status'], 'approved')

    def test_symlinked_note_target_is_refused(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        outside = Path(self.temp.name) / 'outside-target.md'
        outside.write_bytes(note['bytes'])
        note['path'].unlink()
        note['path'].symlink_to(outside)
        result = self.vault.recover()
        self.assertGreaterEqual(len(result['quarantined']) + result['conflicts'], 1, result)
        self.assertEqual(outside.read_bytes(), note['bytes'], 'outside target untouched')

    def test_one_corrupt_journal_does_not_block_a_healthy_one(self):
        nid, pr, note = self.approved_or_pending_note()
        self.interrupt_before_note_write(nid, pr, note)
        bad = self.path / 'System' / 'journal' / '00000000-0000-4000-8000-000000000000.json'
        bad.write_text('{not json', encoding='utf-8')
        result = self.vault.recover()
        self.assertEqual(result['journals_reapplied'], 1, result)
        self.assertEqual(self.vault.find(nid)['meta']['ai_status'], 'approved')
        self.assertGreaterEqual(len(result['quarantined']), 1)


if __name__ == '__main__':
    unittest.main()
