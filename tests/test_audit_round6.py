"""Round-6 audit regression (E01-R): a failed save of the newest version during
manual resolution must leave a durable, discoverable, retryable work item.

The audited gap: after `_observe_extra` failed, the conflict was already
archived, so `recover()` never revisited it and `resolve_conflict()` refused at
its stale `current_sha` pre-check — the newest version had no independent copy
and no way to get one.
"""
import json
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import unittest

from services import vault_core as c
from services.vault_core import Vault, VaultError, sha

ROOT = Path(__file__).resolve().parents[1]


class Round6Base(unittest.TestCase):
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

    # -- setup ---------------------------------------------------------
    def conflicted_bundle(self, text='independent synthetic original'):
        """A finished conflict bundle whose journal is archived."""
        nid = self.vault.capture(text, 'synthetic')
        pr = self.vault.propose(nid)
        note = self.vault.find(nid)
        real = c.atomic_write
        def stop(path, data, expected=None):
            if Path(path) == note['path']:
                raise OSError('injected before note')
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', stop):
            try:
                self.vault.approve(nid, proposal_id=pr['proposal_id'])
            except OSError:
                pass
        journal = c.Journal.load(self.vault.active_journal_files()[0])
        entry = self.vault.conflict_root() / journal['journal_id']
        user = b'user current version before the repair'
        note['path'].write_bytes(user)
        self.vault.recover()
        self.assertTrue((entry / 'meta.json').exists())
        self.assertFalse((self.path / 'System' / 'journal' / f"{journal['journal_id']}.json").exists())
        return nid, note, journal, entry

    def observations(self, entry):
        return json.loads((entry / 'meta.json').read_text(encoding='utf-8'))['observations']

    def recorded(self, entry, data):
        return any(o['sha'] == sha(data) for o in self.observations(entry))

    def verify_all(self, entry):
        bad = []
        for o in self.observations(entry):
            blob = entry / o['file']
            if not blob.exists():
                bad.append((o['role'], 'missing'))
                continue
            got = blob.read_bytes()
            if len(got) != o['bytes'] or sha(got) != o['sha']:
                bad.append((o['role'], 'mismatch'))
        return bad

    def pending_markers(self):
        root = self.path / 'System' / 'conflicts'
        return sorted(root.glob('*/pending-observation.json')) if root.exists() else []

    # -- faults --------------------------------------------------------
    @contextmanager
    def fault_on_staging(self, payload, mode):
        real = Path.write_bytes
        def patched(self, data):
            p = Path(self)
            if p.name.startswith('.staging-') and bytes(data) == payload:
                real(p, b'' if mode == 'zero' else bytes(data)[:3])
                raise OSError('injected staging interruption')
            return real(self, data)
        with patch.object(Path, 'write_bytes', patched):
            yield

    @contextmanager
    def racing_editor(self, note_path, payload):
        real = c.atomic_write
        def patched(path, data=None, expected=None):
            if Path(path) == note_path:
                note_path.write_bytes(payload)
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', patched):
            yield

    def attempt_repair(self, journal, note, latest):
        """Race a repair so the newest version must be preserved; return the error."""
        with self.racing_editor(note['path'], latest):
            try:
                self.vault.resolve_conflict(journal['journal_id'], 'original', expected_sha=self.bundle_sha(journal['journal_id']))
                return None
            except VaultError as exc:
                return str(exc)


class E01RLatestRetryTests(Round6Base):
    """The newest version must be recoverable through a discoverable work item."""

    def _case(self, mode):
        nid, note, journal, entry = self.conflicted_bundle()
        latest = b'independent latest racing editor version'
        with self.fault_on_staging(latest, mode):
            error = self.attempt_repair(journal, note, latest)
        self.assertIsNotNone(error, 'the repair must be refused')
        # 1. The newest bytes stay on disk and were never overwritten.
        self.assertEqual(note['path'].read_bytes(), latest)
        # 2. A durable, discoverable work item exists after the failure.
        self.assertTrue(self.pending_markers(), 'a pending observation must be recorded')
        marker = json.loads(self.pending_markers()[0].read_text(encoding='utf-8'))
        self.assertEqual(marker['expected_sha'], sha(latest))
        self.assertEqual(marker['note_relpath'], note['path'].relative_to(self.path).as_posix())

        # 3. Recovery advances the work item and records the real copy.
        self.vault.recover()
        self.assertEqual(self.pending_markers(), [], 'the work item is cleared once saved')
        self.assertTrue(self.recorded(entry, latest), 'the newest digest must be in observations')
        self.assertEqual(self.verify_all(entry), [], 'every stored copy must verify')
        blob = next(o for o in self.observations(entry) if o['sha'] == sha(latest))
        stored = entry / blob['file']
        self.assertEqual(stored.read_bytes(), latest)
        self.assertEqual(len(stored.read_bytes()), blob['bytes'])
        self.assertEqual(sha(stored.read_bytes()), blob['sha'])

        # 4. Idempotent: two more recoveries change nothing.
        snapshot = (sha(note['path'].read_bytes()),
                    sorted((o['role'], o['sha'], o['bytes']) for o in self.observations(entry)))
        for _ in range(2):
            self.vault.recover()
            self.assertEqual((sha(note['path'].read_bytes()),
                              sorted((o['role'], o['sha'], o['bytes']) for o in self.observations(entry))),
                             snapshot, 'three recoveries must be idempotent')
        self.assertEqual(note['path'].read_bytes(), latest, 'the note is never auto-overwritten')

        # 5. The explicit repair is unblocked now that the binding is current.
        record = self.vault.resolve_conflict(journal['journal_id'], 'original', expected_sha=self.bundle_sha(journal['journal_id']))
        self.assertEqual(record['restored_sha'], journal['original_sha'])
        self.assertEqual(note['path'].read_bytes(), journal['original'])

    def test_latest_zero_byte_staging_failure(self):
        self._case('zero')

    def test_latest_partial_staging_failure(self):
        self._case('partial')

    def test_manifest_write_failure_keeps_the_work_item(self):
        nid, note, journal, entry = self.conflicted_bundle()
        latest = b'independent latest version with a manifest fault'
        with self.fault_on_staging(latest, 'partial'), \
             patch.object(c, 'atomic_write', side_effect=self._let_through(entry)):
            error = self.attempt_repair(journal, note, latest)
        self.assertIsNotNone(error)
        self.assertTrue(self.pending_markers(), 'the work item must survive')
        self.assertEqual(note['path'].read_bytes(), latest)
        self.vault.recover()
        self.assertTrue(self.recorded(entry, latest))
        self.assertEqual(self.verify_all(entry), [])

    def _let_through(self, entry):
        real = c.atomic_write
        def patched(path, data=None, expected=None):
            if Path(path).name == 'meta.json':
                raise OSError('injected manifest failure')
            return real(path, data, expected)
        return patched

    def test_work_item_survives_a_restart(self):
        nid, note, journal, entry = self.conflicted_bundle()
        latest = b'independent latest version across a restart'
        with self.fault_on_staging(latest, 'partial'):
            self.attempt_repair(journal, note, latest)
        self.assertTrue(self.pending_markers())
        # A brand new Vault instance (fresh process) must still discover it.
        fresh = Vault(self.path)
        fresh.recover()
        self.assertTrue(self.recorded(entry, latest))
        self.assertEqual(self.verify_all(entry), [])
        self.assertEqual(self.pending_markers(), [])

    def test_newer_edit_before_recovery_is_observed_and_the_old_one_not_claimed(self):
        nid, note, journal, entry = self.conflicted_bundle()
        raced = b'independent version that never got copied'
        with self.fault_on_staging(raced, 'partial'):
            self.attempt_repair(journal, note, raced)
        self.assertTrue(self.pending_markers())
        # The user edits again before recovery runs.
        newer = b'independent third version after the failure'
        note['path'].write_bytes(newer)
        self.vault.recover()
        self.assertTrue(self.recorded(entry, newer), 'what is on disk now must be preserved')
        self.assertEqual(self.verify_all(entry), [])
        self.assertEqual(note['path'].read_bytes(), newer, 'the newest content stays in place')

    def test_unresolvable_when_the_note_is_gone(self):
        nid, note, journal, entry = self.conflicted_bundle()
        latest = b'independent version whose note then disappears'
        with self.fault_on_staging(latest, 'partial'):
            self.attempt_repair(journal, note, latest)
        note['path'].unlink()
        result = self.vault.recover()
        self.assertTrue(result['incomplete'], 'a missing note must be reported, not faked')
        self.assertTrue(self.pending_markers(), 'the work item stays open')
        self.assertFalse(self.recorded(entry, latest), 'an unsaved version is never claimed')

    def test_old_approval_is_never_replayed(self):
        nid, note, journal, entry = self.conflicted_bundle()
        latest = b'independent latest with approval replay check'
        with self.fault_on_staging(latest, 'partial'):
            self.attempt_repair(journal, note, latest)
        self.vault.recover()
        self.vault.recover()
        receipt = json.loads((self.path / 'Receipts' / f"{journal['receipt_id']}.json")
                             .read_text(encoding='utf-8'))
        self.assertEqual(receipt['status'], 'conflict', 'the conflict event stays terminal')
        self.assertFalse((self.path / 'System' / 'journal' / f"{journal['journal_id']}.json").exists(),
                         'the archived journal must not be replayed')

    def test_reobserved_version_is_not_silently_approved_by_the_old_decision(self):
        """Re-observing a new version must not bind the human's old decision to it."""
        nid, note, journal, entry = self.conflicted_bundle()
        latest = b'independent latest version nobody has reviewed'
        with self.fault_on_staging(latest, 'partial'):
            self.attempt_repair(journal, note, latest)
        self.vault.recover()                       # re-observes `latest`

        # 1. Nothing was published: the event is still a conflict, and the raw body
        #    the human wrote is exactly what sits on disk (no approval rewrote it).
        self.assertEqual(note['path'].read_bytes(), latest)
        receipt = json.loads((self.path / 'Receipts' / f"{journal['receipt_id']}.json")
                             .read_text(encoding='utf-8'))
        self.assertEqual(receipt['status'], 'conflict')
        self.assertTrue(all(r['status'] != 'applied'
                            for r in (json.loads(p.read_text(encoding='utf-8'))
                                      for p in (self.path / 'Receipts').glob('*.json'))),
                        'no receipt may be applied to an unreviewed version')

        # 2. The old decision cannot be re-applied to the new content.
        with self.assertRaises(VaultError):
            self.vault.apply_receipt(journal['receipt_id'], expected_status='pending')

        # 3. The manifest records the new binding and every copy verifies.
        meta = json.loads((entry / 'meta.json').read_text(encoding='utf-8'))
        self.assertEqual(meta['current_sha'], sha(latest))
        self.assertEqual(self.verify_all(entry), [])
        self.assertTrue(self.recorded(entry, latest))


if __name__ == '__main__':
    unittest.main()
