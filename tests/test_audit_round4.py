"""Round-4 audit regressions (D01, D02, conflict-bundle rerun).

Every case reproduces docs/audit/astra_round4_tests.py against 6cce2b9 and then
asserts the required safe behaviour:

  * any current content that is neither `original` nor `intended` is a CONFLICT
  * nothing is ever auto-overwritten, empty and prefix bytes included
  * every necessary version stays retrievable byte-for-byte
  * recovery writes are bound to the version they checked
"""
import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

import unittest

from services import vault_core as c
from services.vault_core import Vault, VaultError, sha

ROOT = Path(__file__).resolve().parents[1]


class Round4Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.path = Path(self.temp.name) / 'Knowledge-OS-Lab'
        shutil.copytree(ROOT / 'vault-lab-template', self.path)
        self.vault = Vault(self.path)

    def bundle_sha(self, journal_id):
        """Digest of the version currently recorded for this conflict (P0-5)."""
        meta = self.vault.conflict_root() / journal_id / 'meta.json'
        return json.loads(meta.read_text(encoding='utf-8'))['current_sha']

    def tearDown(self):
        self.temp.cleanup()

    # -- helpers -------------------------------------------------------
    def journal_pending(self, text='cash original body'):
        """Leave a durable journal whose note write never landed."""
        nid = self.vault.capture(text, 'synthetic')
        pr = self.vault.propose(nid)
        note = self.vault.find(nid)
        real = c.atomic_write
        def stop(path, data, expected=None):
            if Path(path) == note['path']:
                raise OSError('interrupted before note write')
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', stop):
            try:
                self.vault.approve(nid, proposal_id=pr['proposal_id'])
            except OSError:
                pass
        journal_path = self.vault.active_journal_files()[0]
        return nid, note, c.Journal.load(journal_path), journal_path

    def bundle_dir(self, journal_id):
        return self.path / 'System' / 'conflicts' / journal_id

    def stored_versions(self, journal_id):
        """Every version byte-blob currently preserved for this journal, by SHA."""
        entry = self.bundle_dir(journal_id)
        out = {}
        for p in sorted(entry.rglob('*.bin')):
            out[sha(p.read_bytes())] = p.read_bytes()
        return out

    def bundle_meta(self, journal_id):
        return json.loads((self.bundle_dir(journal_id) / 'meta.json').read_text(encoding='utf-8'))

    def receipt_statuses(self):
        return {r['receipt_id']: r.get('status') for r in
                (json.loads(p.read_text(encoding='utf-8')) for p in (self.path / 'Receipts').glob('*.json'))}


class D01PrefixHeuristicTests(Round4Base):
    """A byte-shape prefix is not proof of who wrote the file."""

    def test_D01_shortened_body_matching_intended_prefix_is_conflict(self):
        nid, note, journal, jpath = self.journal_pending()
        edited = journal['new'][:-4]            # looks exactly like a half write
        note['path'].write_bytes(edited)
        before_sha = sha(edited)
        result = self.vault.recover()
        self.assertEqual(note['path'].read_bytes(), edited, 'user truncation must not be undone')
        self.assertEqual(sha(note['path'].read_bytes()), before_sha)
        self.assertEqual(result['conflicts'], 1, result)
        self.assertEqual(result['recovered_from_journal'], 0, 'no heuristic restore is allowed')
        versions = self.stored_versions(journal['journal_id'])
        self.assertIn(sha(edited), versions, 'the user version must be preserved')
        self.assertIn(journal['original_sha'], versions, 'the original version must be preserved')
        self.assertIn(journal['new_sha'], versions, 'the intended version must be preserved')

    def test_D01_emptied_file_is_conflict_not_overwritten(self):
        nid, note, journal, jpath = self.journal_pending()
        note['path'].write_bytes(b'')
        result = self.vault.recover()
        self.assertEqual(note['path'].read_bytes(), b'', 'an empty file must stay empty')
        self.assertEqual(result['conflicts'], 1, result)
        versions = self.stored_versions(journal['journal_id'])
        self.assertIn(sha(b''), versions)
        self.assertIn(journal['original_sha'], versions)
        self.assertIn(journal['new_sha'], versions)

    def test_D01_genuine_half_write_preserves_all_versions(self):
        nid, note, journal, jpath = self.journal_pending()
        note['path'].write_bytes(journal['new'][:8])
        result = self.vault.recover()
        self.assertEqual(note['path'].read_bytes(), journal['new'][:8], 'never auto-overwrite')
        self.assertEqual(result['conflicts'], 1, result)
        versions = self.stored_versions(journal['journal_id'])
        self.assertIn(sha(journal['new'][:8]), versions)
        self.assertIn(journal['original_sha'], versions)
        # The original is recoverable byte-exactly from the bundle.
        self.assertEqual(versions[journal['original_sha']], journal['original'])
        self.assertEqual(sha(versions[journal['original_sha']]), journal['original_sha'])

    def test_D01_unknown_version_is_not_reported_as_success(self):
        nid, note, journal, jpath = self.journal_pending()
        note['path'].write_bytes(b'completely different content')
        result = self.vault.recover()
        self.assertEqual(result['recovered_from_journal'], 0, result)
        self.assertEqual(result['journals_reapplied'], 0, result)
        self.assertEqual(result['journals_completed'], 0, result)
        self.assertEqual(result['conflicts'], 1, result)
        self.assertIn('conflict', set(self.receipt_statuses().values()))


class D02RecoveryWriteBindingTests(Round4Base):
    """Recovery writes must re-check the version they read inside the write."""

    def test_D02_conflict_path_never_writes_the_note(self):
        nid, note, journal, jpath = self.journal_pending()
        original_after_journal = note['bytes']
        editor_saved = original_after_journal + b'\nEDITOR SAVED AFTER RECOVERY READ'
        real = c.atomic_write
        def racing(path, data=None, expected=None):
            if Path(path) == note['path']:
                Path(path).write_bytes(editor_saved)     # editor wins the race
                raise OSError('editor saved first')
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', racing):
            self.vault.recover()
        self.assertEqual(note['path'].read_bytes(), editor_saved,
                         'the recovery must not overwrite the editor save')

    def test_D02_explicit_repair_binds_expected_and_refuses_a_newer_edit(self):
        nid, note, journal, jpath = self.journal_pending()
        note['path'].write_bytes(b'user version A')
        self.vault.recover()
        newer = b'user version B saved after the conflict was written'
        real = c.atomic_write
        def racing(path, data=None, expected=None):
            if Path(path) == note['path'] and expected is not None:
                Path(path).write_bytes(newer)
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', racing):
            with self.assertRaises(VaultError):
                self.vault.resolve_conflict(journal['journal_id'], 'original', expected_sha=self.bundle_sha(journal['journal_id']))
        self.assertEqual(note['path'].read_bytes(), newer, 'the newest edit must survive')
        self.assertIn(sha(newer), self.stored_versions(journal['journal_id']),
                      'the newest edit must also be preserved')

    def test_D02_gate_replay_is_also_bound_to_the_checked_version(self):
        """The re-publish gate writes with expected=; an editor save wins the race."""
        nid, note, journal, jpath = self.journal_pending()
        editor_save = note['bytes'] + b'\nEDITOR SAVED DURING GATE REPLAY'
        real = c.atomic_write
        def racing(path, data=None, expected=None):
            if Path(path) == note['path']:
                Path(path).write_bytes(editor_save)
                raise OSError('editor saved first')
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', racing):
            self.vault.recover()
        self.assertEqual(note['path'].read_bytes(), editor_save,
                         'the editor save must never be overwritten by a replayed gate write')

    def test_D02_explicit_repair_restores_original_byte_exactly(self):
        nid, note, journal, jpath = self.journal_pending()
        note['path'].write_bytes(b'user version to be replaced deliberately')
        self.vault.recover()
        self.vault.resolve_conflict(journal['journal_id'], 'original', expected_sha=self.bundle_sha(journal['journal_id']))
        self.assertEqual(note['path'].read_bytes(), journal['original'])
        self.assertEqual(sha(note['path'].read_bytes()), journal['original_sha'])


class D03ConflictBundleRerunTests(Round4Base):
    """Re-running recovery must never overwrite an already preserved version."""

    def test_D03_rerun_keeps_every_observed_version(self):
        nid, note, journal, jpath = self.journal_pending()
        first = b'user version one'
        note['path'].write_bytes(first)
        self.vault.recover()
        versions_after_first = self.stored_versions(journal['journal_id'])
        self.assertIn(sha(first), versions_after_first)

        # Simulate "bundle saved, event not finalised" then a further user edit.
        # Re-open the transaction by putting the journal back in the active area.
        archived = list((self.path / 'System' / 'journal' / 'archive').glob('*.json'))[0]
        replay_copy = self.path / 'System' / 'journal' / archived.name
        replay_copy.write_bytes(archived.read_bytes())
        second = b'user version two after interruption'
        note['path'].write_bytes(second)
        self.vault.recover()

        versions = self.stored_versions(journal['journal_id'])
        self.assertIn(sha(first), versions, 'the first user version must not be overwritten')
        self.assertIn(sha(second), versions, 'the second user version must be preserved')
        self.assertIn(journal['original_sha'], versions)
        self.assertIn(journal['new_sha'], versions)
        self.assertEqual(versions[journal['original_sha']], journal['original'])
        self.assertEqual(versions[journal['new_sha']], journal['new'])
        self.assertEqual(note['path'].read_bytes(), second, 'the newest content stays in place')

    def test_D03_bundle_is_complete_before_the_event_is_finalised(self):
        nid, note, journal, jpath = self.journal_pending()
        note['path'].write_bytes(b'observed content for ordering check')
        self.vault.recover()
        meta = self.bundle_meta(journal['journal_id'])
        # meta.json is written last and must account for every stored version.
        stored = self.stored_versions(journal['journal_id'])
        for entry in meta['observations']:
            self.assertIn(entry['sha'], stored)
        self.assertIn('conflict', set(self.receipt_statuses().values()))


class IdempotenceAndPositiveControlTests(Round4Base):
    def test_three_recovers_keep_state_and_preserved_versions(self):
        nid, note, journal, jpath = self.journal_pending()
        note['path'].write_bytes(b'user content held across three recoveries')
        self.vault.recover()
        first = (sha(note['path'].read_bytes()), sorted(self.stored_versions(journal['journal_id'])),
                 sorted(self.receipt_statuses().items()))
        for _ in range(2):
            self.vault.recover()
            current = (sha(note['path'].read_bytes()), sorted(self.stored_versions(journal['journal_id'])),
                       sorted(self.receipt_statuses().items()))
            self.assertEqual(current, first, 'three recoveries must not change business state')

    def test_terminal_transaction_is_never_re_executed(self):
        nid, note, journal, jpath = self.journal_pending()
        note['path'].write_bytes(b'conflict content')
        self.vault.recover()
        state_one = (sha(note['path'].read_bytes()), sorted(self.stored_versions(journal['journal_id'])))
        self.vault.recover()
        self.vault.recover()
        self.assertEqual((sha(note['path'].read_bytes()), sorted(self.stored_versions(journal['journal_id']))),
                         state_one)
        # The conflict event stays terminal; it is never turned into a publication.
        self.assertEqual(set(self.receipt_statuses().values()), {'conflict'})

    def test_positive_control_original_matches_publishes(self):
        nid, note, journal, jpath = self.journal_pending()
        result = self.vault.recover()               # note still equals original
        self.assertEqual(result['journals_reapplied'], 1, result)
        self.assertEqual(result['conflicts'], 0, result)
        self.assertEqual(self.vault.find(nid)['meta']['ai_status'], 'approved')

    def test_positive_control_intended_matches_just_marks(self):
        nid, note, journal, jpath = self.journal_pending()
        note['path'].write_bytes(journal['new'])     # the write had landed
        result = self.vault.recover()
        self.assertEqual(result['journals_completed'], 1, result)
        self.assertEqual(result['conflicts'], 0, result)
        self.assertEqual(self.vault.find(nid)['meta']['ai_status'], 'approved')
        self.assertEqual(sorted(p.name for p in (self.path / 'System' / 'journal').glob('*.json')), [])


if __name__ == '__main__':
    unittest.main()
