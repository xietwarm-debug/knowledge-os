"""Local-model adapter regressions (mock transport; no real endpoint contacted)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.model_adapter import (LocalModelClient, ModelAdapterError,  # noqa: E402
                                    build_client, is_loopback)

CONTRACT_ANSWER = json.dumps({
    'suggested_title': '现金流与利润的时间差',
    'type': 'question', 'statement_kind': 'question',
    'domain_ids': ['D07'], 'approved_topic_ids': [], 'links': [],
    'verification': 'unverified'}, ensure_ascii=False)


class FakeTransport:
    def __init__(self, response, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def __call__(self, url, payload, timeout=120, headers=None):
        self.calls.append({'url': url, 'payload': payload, 'headers': headers or {}})
        if self.error:
            raise self.error
        return self.response


class LocalAdapterTests(unittest.TestCase):
    def test_loopback_detection(self):
        self.assertTrue(is_loopback('http://127.0.0.1:11434'))
        self.assertTrue(is_loopback('http://localhost:8080/v1'))
        self.assertFalse(is_loopback('https://api.example.com'))

    def test_ollama_flavour_builds_the_native_call(self):
        transport = FakeTransport({'message': {'content': CONTRACT_ANSWER}})
        client = LocalModelClient('http://127.0.0.1:11434', 'qwen2.5:7b',
                                  flavor='ollama', transport=transport)
        out = client.ask('qwen2.5:7b', 'hello', cap=256)
        self.assertEqual(out['answer'], CONTRACT_ANSWER)
        call = transport.calls[0]
        self.assertTrue(call['url'].endswith('/api/chat'))
        self.assertEqual(call['payload']['model'], 'qwen2.5:7b')
        self.assertFalse(call['payload']['stream'])
        self.assertEqual(call['payload']['options']['num_predict'], 256)
        self.assertEqual(call['headers'], {}, 'a loopback endpoint needs no key')

    def test_openai_flavour_builds_a_chat_completion(self):
        transport = FakeTransport({'choices': [{'message': {'content': CONTRACT_ANSWER}}]})
        client = LocalModelClient('http://127.0.0.1:8080', 'qwen2.5:7b', transport=transport)
        out = client.ask('qwen2.5:7b', 'hello')
        self.assertEqual(out['answer'], CONTRACT_ANSWER)
        call = transport.calls[0]
        self.assertTrue(call['url'].endswith('/v1/chat/completions'))
        self.assertEqual(call['payload']['temperature'], 0)
        self.assertEqual(call['payload']['messages'][0]['role'], 'user')

    def test_non_loopback_endpoint_without_a_key_is_refused(self):
        with self.assertRaises(ModelAdapterError):
            LocalModelClient('https://api.example.com', 'x')

    def test_key_is_forwarded_only_when_given(self):
        transport = FakeTransport({'choices': [{'message': {'content': 'ok'}}]})
        client = LocalModelClient('http://127.0.0.1:8080', 'm', transport=transport, key='k-local')
        client.ask('m', 'hi')
        self.assertEqual(transport.calls[0]['headers'].get('Authorization'), 'Bearer k-local')

    def test_empty_completion_is_an_error_not_a_silent_success(self):
        transport = FakeTransport({'choices': [{'message': {'content': '   '}}]})
        client = LocalModelClient('http://127.0.0.1:8080', 'm', transport=transport)
        with self.assertRaises(ModelAdapterError):
            client.ask('m', 'hi')

    def test_unknown_shape_is_reported(self):
        transport = FakeTransport({'unexpected': 1})
        client = LocalModelClient('http://127.0.0.1:8080', 'm', transport=transport)
        with self.assertRaises(ModelAdapterError):
            client.ask('m', 'hi')

    def test_transport_failure_is_wrapped(self):
        transport = FakeTransport(None, error=ModelAdapterError('HTTP 500'))
        client = LocalModelClient('http://127.0.0.1:8080', 'm', transport=transport)
        with self.assertRaises(ModelAdapterError):
            client.ask('m', 'hi')

    def test_config_factory_prefers_the_local_model(self):
        client, model = build_client({'local_model': {'base_url': 'http://127.0.0.1:11434',
                                                      'model': 'qwen2.5:7b',
                                                      'flavor': 'ollama'}})
        self.assertIsInstance(client, LocalModelClient)
        self.assertEqual(model, 'qwen2.5:7b')

    def test_config_factory_returns_none_without_a_model(self):
        self.assertIsNone(build_client(None))
        self.assertIsNone(build_client({}))


class LocalModelThroughEngineTests(unittest.TestCase):
    """The adapter must plug into the same contract path as a remote model."""

    def test_answer_is_merged_through_the_contract_and_gated(self):
        import shutil
        import tempfile
        from services.vault_core import Vault
        tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
        try:
            vault_path = Path(tmp.name) / 'Knowledge-OS-Lab'
            shutil.copytree(ROOT / 'vault-lab-template', vault_path)
            vault = Vault(vault_path)
            nid = vault.capture('为什么一家店盈利却没钱发工资？', 'synthetic')
            transport = FakeTransport({'choices': [{'message': {'content': CONTRACT_ANSWER}}]})
            client = LocalModelClient('http://127.0.0.1:8080', 'qwen2.5:7b', transport=transport)
            proposal = vault.propose(nid, (client, 'qwen2.5:7b'))
            self.assertEqual(proposal['remote_status'], 'applied')
            self.assertEqual(proposal['model_id'], 'qwen2.5:7b')
            self.assertEqual(proposal['response']['domain_ids'], ['D07'])
            self.assertEqual(proposal['response']['suggested_title'], '现金流与利润的时间差')
            # The contract travels in the prompt itself.
            self.assertIn('suggested_title', transport.calls[0]['payload']['messages'][0]['content'])

            # A hostile local answer must degrade, not be accepted.
            bad = FakeTransport({'choices': [{'message': {'content': json.dumps({'type': []})}}]})
            client2 = LocalModelClient('http://127.0.0.1:8080', 'm', transport=bad)
            proposal2 = vault.propose(nid, (client2, 'm'))
            self.assertEqual(proposal2['remote_status'], 'rejected_by_contract')
            self.assertEqual(proposal2['model_id'], 'local-controlled-rules-v1')
        finally:
            tmp.cleanup()


if __name__ == '__main__':
    unittest.main()
