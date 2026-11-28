"""Round-5 audit regressions (E01): a truncated conflict copy must never be
mistaken for a complete one.

Each case injects a fault while a version copy is being persisted into the
conflict bundle, then asserts:

  * the note itself is never modified,
  * every version referenced by meta.json matches on disk in bytes and SHA-256,
  * an incomplete bundle is NOT reported as success and NOT archived,
  * re-running recovery completes the repair, or stays explicitly blocked,
  * three consecutive recoveries neither lose nor rewrite a valid version.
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


def last_file_for(observations, role):
    matches = [o for o in observations if o['role'] == role]
    if not matches:
        raise AssertionError(f'no observation recorded for role {role!r}')
    return matches[-1]['file']


class Round5Base(unittest.TestCase):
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
    def pending_journal(self, text='original synthetic'):
        nid = self.vault.capture(text, 'synthetic')
        pr = self.vault.propose(nid)
        note = self.vault.find(nid)
        before = {p.name for p in self.vault.active_journal_files()}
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
        created = [p for p in self.vault.active_journal_files() if p.name not in before]
        self.assertEqual(len(created), 1, 'exactly one new journal must have been created')
        return nid, note, c.Journal.load(created[0])

    def entry_for(self, journal):
        return self.vault.conflict_root() / journal['journal_id']

    def observations(self, entry):
        meta_path = entry / 'meta.json'
        self.assertTrue(meta_path.exists(), 'meta.json is the completeness marker')
        return json.loads(meta_path.read_text(encoding='utf-8'))['observations']

    def damaged_roles(self, entry):
        """Declared copies whose bytes on disk do not match the manifest."""
        if not (entry / 'meta.json').exists():
            return []
        bad = []
        for obs in self.observations(entry):
            blob = entry / obs['file']
            if not blob.exists():
                bad.append((obs['role'], 'missing file'))
                continue
            data = blob.read_bytes()
            if len(data) != obs['bytes']:
                bad.append((obs['role'], f"length {len(data)} != {obs['bytes']}"))
            elif sha(data) != obs['sha']:
                bad.append((obs['role'], 'sha mismatch'))
        return bad

    def journal_is_active(self, journal):
        return (self.path / 'System' / 'journal' / f"{journal['journal_id']}.json").exists()

    def receipt_status(self, journal):
        p = self.path / 'Receipts' / f"{journal['receipt_id']}.json"
        return json.loads(p.read_text(encoding='utf-8')).get('status')

    # -- fault injection -----------------------------------------------
    @contextmanager
    def fault_on_version_write(self, mode, digest=None):
        """Interrupt writing a version copy: zero bytes or a short prefix."""
        real = Path.write_bytes
        def patched(self, data):
            p = Path(self)
            is_version_copy = p.suffix == '.bin' and (p.parent.name == 'versions' or '.staging-' in p.name)
            payload = bytes(data)
            if is_version_copy and (digest is None or sha(payload) == digest):
                if mode == 'zero':
                    real(p, b'')
                    raise OSError('injected: zero byte version copy')
                if mode == 'partial':
                    real(p, payload[:3])
                    raise OSError('injected: partial version copy')
            return real(self, data)
        with patch.object(Path, 'write_bytes', patched):
            yield

    @contextmanager
    def fault_on_file(self, name, message='injected'):
        real = c.atomic_write
        def patched(path, data=None, expected=None):
            if Path(path).name == name:
                raise OSError(message)
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', patched):
            yield


class E01SingleRunFaultTests(Round5Base):
    """A fault while persisting any role must leave the transaction retryable."""

    ROLES = ('original', 'intended', 'current')

    def _case(self, role, mode):
        nid, note, journal = self.pending_journal()
        user = b'user version to preserve'
        note['path'].write_bytes(user)
        digest = {'original': journal['original_sha'], 'intended': journal['new_sha'],
                  'current': sha(user)}[role]
        with self.fault_on_version_write(mode, digest):
            result = self.vault.recover()
        entry = self.entry_for(journal)

        # 1. The note is untouched.
        self.assertEqual(note['path'].read_bytes(), user, 'the note must never be rewritten')
        # 2. The transaction is NOT finalised or archived.
        self.assertTrue(self.journal_is_active(journal),
                        f'{role}/{mode}: the journal must stay active for a retry')
        self.assertNotEqual(self.receipt_status(journal), 'conflict',
                            f'{role}/{mode}: the event must not be finalised')
        self.assertTrue(result.get('incomplete'), f'{role}/{mode}: the failure must be reported')
        # 3. Whatever the manifest claims must actually verify.
        self.assertEqual(self.damaged_roles(entry), [],
                         f'{role}/{mode}: meta.json must never reference a damaged copy')

        # 4. A retry completes the repair with every version intact.
        self.vault.recover()
        self.assertFalse(self.journal_is_active(journal), f'{role}/{mode}: retry must complete')
        self.assertEqual(self.damaged_roles(entry), [], f'{role}/{mode}: all copies verify after retry')
        obs = self.observations(entry)
        self.assertEqual((entry / last_file_for(obs, 'original')).read_bytes(), journal['original'])
        self.assertEqual((entry / last_file_for(obs, 'intended')).read_bytes(), journal['new'])
        self.assertEqual((entry / last_file_for(obs, 'current')).read_bytes(), user)
        for o in obs:
            self.assertEqual(sha((entry / o['file']).read_bytes()), o['sha'])
            self.assertEqual(len((entry / o['file']).read_bytes()), o['bytes'])
        self.assertEqual(note['path'].read_bytes(), user, 'the retry still must not touch the note')

    def test_original_zero_byte_copy(self):
        self._case('original', 'zero')

    def test_original_partial_copy(self):
        self._case('original', 'partial')

    def test_intended_zero_byte_copy(self):
        self._case('intended', 'zero')

    def test_intended_partial_copy(self):
        self._case('intended', 'partial')

    def test_current_zero_byte_copy(self):
        self._case('current', 'zero')

    def test_current_partial_copy(self):
        self._case('current', 'partial')

    def test_latest_partial_copy_from_observe_extra(self):
        """The newest version seen during a repair must verify too."""
        nid, note, journal = self.pending_journal()
        note['path'].write_bytes(b'user version A')
        self.vault.recover()
        entry = self.entry_for(journal)
        latest = b'newest version from a racing editor'
        real = c.atomic_write
        def racing(path, data=None, expected=None):
            if Path(path) == note['path'] and expected is not None:
                Path(path).write_bytes(latest)
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', racing):
            with self.fault_on_version_write('partial', sha(latest)):
                with self.assertRaises(VaultError):
                    self.vault.resolve_conflict(journal['journal_id'], 'original', expected_sha=self.bundle_sha(journal['journal_id']))
        # The manifest must never advertise a copy that failed its integrity check.
        self.assertEqual(self.damaged_roles(entry), [], 'latest: no damaged copy may be declared')
        self.assertEqual(note['path'].read_bytes(), latest, 'the newest bytes stay on disk')
        # A later retry can still preserve the newest version.
        self.vault.recover()
        self.assertEqual(self.damaged_roles(entry), [])

    def test_preexisting_copy_with_wrong_content_is_regenerated(self):
        nid, note, journal = self.pending_journal()
        user = b'user version with a stale blob already on disk'
        note['path'].write_bytes(user)
        entry = self.entry_for(journal)
        versions = entry / 'versions'
        versions.mkdir(parents=True, exist_ok=True)
        (versions / f'{sha(user)}.bin').write_bytes(b'not the real bytes')
        self.vault.recover()
        obs = self.observations(entry)
        self.assertEqual(self.damaged_roles(entry), [],
                         'an existing copy must be verified, never trusted by file name')
        current_blob = entry / last_file_for(obs, 'current')
        self.assertEqual(current_blob.read_bytes(), user)
        self.assertEqual(sha(current_blob.read_bytes()), sha(user))
        self.assertTrue(list((entry / 'damaged').glob('*.bin')),
                        'the damaged copy must be kept as evidence, not silently dropped')


class E01BookkeepingOrderTests(Round5Base):
    """Completeness is declared only after every copy verifies."""

    def test_bundle_complete_but_meta_missing_keeps_the_transaction_active(self):
        nid, note, journal = self.pending_journal()
        user = b'user content for the meta interruption case'
        note['path'].write_bytes(user)
        with self.fault_on_file('meta.json'):
            result = self.vault.recover()
        entry = self.entry_for(journal)
        self.assertTrue(self.journal_is_active(journal), 'the transaction must stay retryable')
        self.assertNotEqual(self.receipt_status(journal), 'conflict',
                            'the event must not be finalised before meta.json exists')
        self.assertTrue(result.get('incomplete'), result)
        self.assertFalse((entry / 'meta.json').exists(), 'no completeness marker may be written')
        self.vault.recover()
        self.assertFalse(self.journal_is_active(journal), 'a successful retry archives the journal')
        self.assertEqual(self.damaged_roles(entry), [])
        self.assertEqual(note['path'].read_bytes(), user)

    def test_meta_written_but_event_not_finalised_keeps_the_transaction_active(self):
        nid, note, journal = self.pending_journal()
        user = b'user content for the finalise interruption case'
        note['path'].write_bytes(user)
        with self.fault_on_file(f"{journal['receipt_id']}.json"):
            result = self.vault.recover()
        entry = self.entry_for(journal)
        self.assertTrue(self.journal_is_active(journal), 'the transaction must stay retryable')
        self.assertTrue(result.get('incomplete'), result)
        self.assertEqual(self.damaged_roles(entry), [], 'stored versions stay valid')
        self.vault.recover()
        self.assertFalse(self.journal_is_active(journal))
        self.assertEqual(self.receipt_status(journal), 'conflict')
        self.assertEqual(note['path'].read_bytes(), user)
        self.assertEqual(self.damaged_roles(entry), [])

    def test_one_damaged_transaction_does_not_block_a_healthy_one(self):
        nid_a, note_a, journal_a = self.pending_journal('first original body')
        note_a['path'].write_bytes(b'first user version')
        nid_b, note_b, journal_b = self.pending_journal('second original body')
        note_b['path'].write_bytes(b'second user version')
        with self.fault_on_version_write('partial', sha(b'first user version')):
            result = self.vault.recover()
        self.assertTrue(self.journal_is_active(journal_a), 'the damaged one stays retryable')
        self.assertFalse(self.journal_is_active(journal_b), 'the healthy one must still complete')
        self.assertEqual(self.damaged_roles(self.entry_for(journal_b)), [])
        self.assertEqual(note_b['path'].read_bytes(), b'second user version')
        self.assertTrue(result.get('incomplete'), result)
        self.vault.recover()
        self.assertFalse(self.journal_is_active(journal_a))
        self.assertEqual(self.damaged_roles(self.entry_for(journal_a)), [])
        self.assertEqual(note_a['path'].read_bytes(), b'first user version')


class E01StabilityTests(Round5Base):
    """Repeated recovery, explicit repair, and the D01/D02 guarantees."""

    def test_three_recoveries_keep_every_version_intact(self):
        nid, note, journal = self.pending_journal()
        user = b'user version held across three recoveries'
        note['path'].write_bytes(user)
        self.vault.recover()
        entry = self.entry_for(journal)
        first = (sha(note['path'].read_bytes()),
                 sorted((o['role'], o['sha'], o['bytes']) for o in self.observations(entry)))
        for _ in range(2):
            self.vault.recover()
            current = (sha(note['path'].read_bytes()),
                       sorted((o['role'], o['sha'], o['bytes']) for o in self.observations(entry)))
            self.assertEqual(current, first, 'three recoveries must not change any version')
        self.assertEqual(self.damaged_roles(entry), [])

    def test_resolve_conflict_reads_and_verifies_preserved_versions(self):
        nid, note, journal = self.pending_journal()
        note['path'].write_bytes(b'user version before explicit repair')
        self.vault.recover()
        entry = self.entry_for(journal)
        record = self.vault.resolve_conflict(journal['journal_id'], 'original', expected_sha=self.bundle_sha(journal['journal_id']))
        self.assertEqual(record['restored_sha'], journal['original_sha'])
        self.assertEqual(note['path'].read_bytes(), journal['original'])
        self.assertEqual(self.damaged_roles(entry), [])
        intended = entry / last_file_for(self.observations(entry), 'intended')
        intended.write_bytes(b'tampered')
        with self.assertRaises(VaultError):
            self.vault.resolve_conflict(journal['journal_id'], 'intended', expected_sha=self.bundle_sha(journal['journal_id']))

    def test_D01_unknown_version_still_preserved_not_overwritten(self):
        nid, note, journal = self.pending_journal()
        note['path'].write_bytes(b'arbitrary third version')
        result = self.vault.recover()
        self.assertEqual(result['conflicts'], 1, result)
        self.assertEqual(note['path'].read_bytes(), b'arbitrary third version')
        self.assertEqual(self.damaged_roles(self.entry_for(journal)), [])

    def test_D02_editor_save_during_recovery_still_wins(self):
        nid, note, journal = self.pending_journal()
        editor = b'editor bytes saved during recovery'
        real = c.atomic_write
        def racing(path, data=None, expected=None):
            if Path(path) == note['path'] and expected is not None:
                Path(path).write_bytes(editor)
            return real(path, data, expected)
        with patch.object(c, 'atomic_write', racing):
            self.vault.recover()
        self.assertEqual(note['path'].read_bytes(), editor)


if __name__ == '__main__':
    unittest.main()
