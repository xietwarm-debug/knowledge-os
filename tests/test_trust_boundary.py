"""Phase 1.1.1 trust-boundary regressions (P1-AI-3 / P1-AI-4).

A loopback address is a network fact, not a trust statement: private notes may
only reach a local model the operator explicitly authorised, and never a remote
gateway.
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services import model_adapter  # noqa: E402
from services.remote_gate import RecordingClient  # noqa: E402
from services.vault_core import Vault, VaultError  # noqa: E402


class TrustBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
        self.path = Path(self.tmp.name) / 'Knowledge-OS-Lab'
        shutil.copytree(ROOT / 'vault-lab-template', self.path)
        self.vault = Vault(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def private_note(self):
        return self.vault.capture('我的私人日记：今天很累', 'private')

    def synthetic_note(self):
        return self.vault.capture('现金流为什么紧张', 'synthetic')

    # -- engine level ---------------------------------------------------
    def test_private_note_is_refused_without_authorisation(self):
        nid = self.private_note()
        client = RecordingClient(answer='{}')
        with self.assertRaises(VaultError) as ctx:
            self.vault.propose(nid, (client, 'mock'))
        self.assertIn('privacy', str(ctx.exception).lower())
        self.assertEqual(client.prompts, [], 'nothing may be built for a private note')

    def test_private_note_is_allowed_only_when_explicitly_authorised(self):
        nid = self.private_note()
        answer = json.dumps({'type': 'idea', 'statement_kind': 'unspecified', 'domain_ids': [],
                             'approved_topic_ids': [], 'links': [], 'verification': 'unverified'})
        client = RecordingClient(answer=answer)
        proposal = self.vault.propose(nid, (client, 'mock'), allow_private=True)
        self.assertEqual(proposal['remote_status'], 'applied')
        self.assertEqual(len(client.prompts), 1)

    def test_allow_private_does_not_unlock_synthetic_mislabelled_notes(self):
        """The flag is for genuine private notes, not a bypass for anything."""
        nid = self.synthetic_note()
        with self.assertRaises(VaultError):
            self.vault.propose(nid, (RecordingClient(answer='{}'), 'mock'), allow_private=True)

    def test_remote_gateway_can_never_be_used_for_private_content(self):
        nid = self.private_note()
        with self.assertRaises(VaultError):
            self.vault.propose(nid, (RecordingClient(answer='{}'), 'remote'), allow_private=False)

    # -- adapter / config level ----------------------------------------
    def test_non_loopback_local_endpoint_requires_a_key(self):
        with self.assertRaises(model_adapter.ModelAdapterError):
            model_adapter.LocalModelClient('https://example.com', 'm')

    def test_loopback_is_detected_but_is_not_a_trust_statement(self):
        self.assertTrue(model_adapter.is_loopback('http://127.0.0.1:11434'))
        # is_loopback alone must never imply permission: the bridge requires an
        # explicit trusts_private flag as well.
        sys.path.insert(0, str(ROOT / 'tools'))
        import bridge
        meta = {'privacy': 'private'}
        original = model_adapter.build_client
        try:
            def fake_build(cfg):
                client = model_adapter.LocalModelClient('http://127.0.0.1:11434', 'm',
                                                        flavor='ollama', transport=lambda *a, **k: {})
                return client, 'm'
            model_adapter.build_client = fake_build
            model_adapter.load_config = lambda root=None: {'local_model': {
                'base_url': 'http://127.0.0.1:11434', 'model': 'm', 'flavor': 'ollama',
                'trusts_private': False}}
            _, allow = bridge.engine_for(meta)
            self.assertFalse(allow, 'loopback without trusts_private must not permit private notes')

            model_adapter.load_config = lambda root=None: {'local_model': {
                'base_url': 'http://127.0.0.1:11434', 'model': 'm', 'flavor': 'ollama',
                'trusts_private': True}}
            _, allow = bridge.engine_for(meta)
            self.assertTrue(allow, 'explicit authorisation on loopback may permit it')
        finally:
            model_adapter.build_client = original

    def test_models_example_documents_the_trust_flag(self):
        example = json.loads((ROOT / 'config' / 'models.example.json').read_text(encoding='utf-8'))
        self.assertIn('local_model', example)
        self.assertIn('trusts_private', example['local_model'])
        self.assertFalse(example['local_model']['trusts_private'],
                         'the shipped example must default to refusing private content')


if __name__ == '__main__':
    unittest.main()
