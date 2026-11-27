import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from tools import gateway as g


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Authorization') != 'Bearer mock-key':
            return self.send_json(401, {'secret': 'must-not-log'})
        if self.path == '/v1/models':
            return self.send_json(200, {'data': [{'id': 'mock-model'}, {'id': 'mock-model'}]})
        self.send_response(302)
        self.send_header('Location', '/v1/models')
        self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.headers.get('Authorization') != 'Bearer mock-key':
            return self.send_json(401, {'error': 'secret'})
        if body.get('model') == 'malformed':
            return self.send_json(200, {'choices': []})
        if body.get('model') == 'echo-secret':
            return self.send_json(200, {'choices': [{'message': {'content': 'mock-key'}}]})
        answer = '{"ok":true,"type":"question"}'
        if body.get('tools'):
            return self.send_json(200, {'choices': [{'message': {'content': None, 'tool_calls': [{'id': 'call-1', 'type': 'function', 'function': {'name': 'get_public_timezone', 'arguments': '{"city":"Shanghai"}'}}]}, 'finish_reason': 'tool_calls'}], 'usage': {'total_tokens': 15}})
        if self.path == '/v1/responses':
            return self.send_json(200, {'output': [{'content': [{'type': 'output_text', 'text': answer}]}], 'status': 'completed'})
        return self.send_json(200, {'choices': [{'message': {'content': answer}, 'finish_reason': 'stop'}],
                                    'usage': {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15}})


class GatewayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.cfg = {'base_url': f'http://127.0.0.1:{cls.server.server_port}/v1', 'timeout_seconds': 3,
                   'max_output_tokens': 500, 'models': {'kimi': 'mock-model'}}

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def test_discovery(self):
        self.assertEqual(g.Client(self.cfg, 'mock-key').discover(), ['mock-model'])

    def test_chat_probe(self):
        res = g.synthetic_probe(g.Client(self.cfg, 'mock-key'), 'mock-model', 'chat')
        self.assertTrue(res['exact_json_pass'])
        self.assertEqual(res['usage']['total_tokens'], 15)

    def test_tools_probe_never_executes(self):
        res = g.tool_probe(g.Client(self.cfg, 'mock-key'), 'mock-model')
        self.assertTrue(res['tool_call_pass'])
        self.assertFalse(res['executed'])

    def test_responses_probe(self):
        res = g.synthetic_probe(g.Client(self.cfg, 'mock-key'), 'mock-model', 'responses')
        self.assertTrue(res['exact_json_pass'])
        self.assertIsNone(res['usage'])

    def test_auth_safe_failure(self):
        with self.assertRaisesRegex(g.GatewayError, '^HTTP 401;'):
            g.Client(self.cfg, 'wrong-key').discover()

    def test_redirect_blocked(self):
        cfg = dict(self.cfg, base_url=self.cfg['base_url'] + '/redirect')
        with self.assertRaisesRegex(g.GatewayError, '^HTTP 302;'):
            g.Client(cfg, 'mock-key').discover()

    def test_malformed_response(self):
        with self.assertRaisesRegex(g.GatewayError, 'Unexpected response shape'):
            g.Client(self.cfg, 'mock-key').ask('malformed', 'test')

    def test_redacts_key(self):
        r = g.Client(self.cfg, 'mock-key').ask('echo-secret', 'test')
        self.assertEqual(r['answer'], '[REDACTED]')

    def test_no_send_no_secret_read(self):
        with patch.object(g, 'secret', side_effect=AssertionError('must not read')):
            self.assertEqual(g.main(['probe', '--model', 'kimi']), 2)

    def test_model_mapping(self):
        self.assertEqual(g.model_id(self.cfg, 'kimi'), 'mock-model')
        with self.assertRaisesRegex(g.GatewayError, 'Alias not configured'):
            g.model_id(self.cfg, 'mimo')

    def test_bad_public_input(self):
        with self.assertRaises(g.GatewayError):
            g.public_input('../private.md')

    def test_task_prompt(self):
        self.assertIn('R05', g.read_json(g.ROOT/'config'/'tasks.json'))
        self.assertIn('灵感宇宙', g.task_prompt('R05'))
        with self.assertRaises(g.GatewayError):
            g.task_prompt('R99')

    def test_config_reject_remote_url(self):
        cfg = {'base_url': 'https://example.com/v1', 'models': {}}
        with patch.object(g, 'read_json', return_value=cfg):
            with self.assertRaisesRegex(g.GatewayError, 'only permits'):
                g.config()

    def test_batch_uses_configured_model_and_reports(self):
        cfg = dict(self.cfg, max_parallel=2)
        with tempfile.TemporaryDirectory(dir=g.ROOT) as tmp:
            with patch.object(g, 'config', return_value=cfg), patch.object(g, 'secret', return_value='mock-key'), patch.object(g, 'RAW', Path(tmp)):
                self.assertEqual(g.main(['batch', '--job', 'R03:kimi', '--job', 'R05:kimi', '--send']), 0)
                reports = list(Path(tmp).glob('batch-*.json'))
                self.assertEqual(len(reports), 1)
                result = json.loads(reports[0].read_text(encoding='utf-8'))
                self.assertEqual([r['task'] for r in result], ['R03', 'R05'])
                self.assertTrue(all(r['status'] == 'received' for r in result))
                self.assertNotIn('mock-key', reports[0].read_text(encoding='utf-8'))

    def test_batch_stops_after_access_or_billing_error(self):
        class Refused:
            calls = 0
            def __init__(self, cfg, key):
                pass
            def ask(self, *args):
                Refused.calls += 1
                raise g.GatewayError('HTTP 402; check proxy configuration or access.')
        cfg = dict(self.cfg, max_parallel=1)
        with tempfile.TemporaryDirectory(dir=g.ROOT) as tmp:
            with patch.object(g, 'config', return_value=cfg), patch.object(g, 'secret', return_value='mock-key'), patch.object(g, 'Client', Refused), patch.object(g, 'RAW', Path(tmp)):
                self.assertEqual(g.main(['batch', '--job', 'R03:kimi', '--job', 'R05:kimi', '--send']), 1)
        self.assertEqual(Refused.calls, 1)

    def test_strict_benchmark_contract(self):
        candidate = [{'id': 'N01'}]
        base = {'type': 'idea', 'domains': ['D01'], 'links': ['N01'], 'verified': False}
        self.assertTrue(g.valid_label(base, candidate))
        for bad in [dict(base, domains=['D99']), dict(base, domains=['D01', 'D01']),
                    dict(base, links=['missing']), dict(base, links=[1]), dict(base, extra=True)]:
            self.assertFalse(g.valid_label(bad, candidate))

    def test_benchmark_scores_expected(self):
        cases = g.read_json(g.ROOT/'sandbox'/'fixtures'/'model_eval.json')
        class Fake:
            def ask(self, model, prompt, cap=None):
                data = json.loads(prompt.split('\n')[-1])
                assert set(data) == {'id', 'record', 'candidates'}
                case = next(c for c in cases if c['id'] == data['id'])
                label = case.get('alternatives', [case['expected']])[0]
                return {'answer': json.dumps(label), 'status': 'received'}
        result = g.benchmark(Fake(), 'mock-model')
        self.assertEqual(result['passed'], len(cases))
        self.assertEqual(result['total'], len(cases))

    def test_public_input_valid(self):
        with tempfile.TemporaryDirectory(dir=g.ROOT) as tmp:
            p = Path(tmp)
            (p/'approved.md').write_text('public text', encoding='utf-8')
            with patch.object(g, 'PUBLIC', p):
                self.assertEqual(g.public_input('approved.md'), 'public text')

    def test_benchmark_fixture_integrity(self):
        cases = g.read_json(g.ROOT/'sandbox'/'fixtures'/'model_eval.json')
        self.assertGreaterEqual(len(cases), 20)
        self.assertEqual(len(cases), len({case['id'] for case in cases}))
        for case in cases:
            for label in [case['expected'], *case.get('alternatives', [])]:
                self.assertTrue(set(label['links']) <= {c['id'] for c in case['candidates']})
                self.assertIs(label['verified'], False)

    def test_benchmark_stops_after_billing_error(self):
        class Refused:
            def ask(self, *args, **kwargs):
                raise g.GatewayError('HTTP 402; check proxy configuration or access.')
        r = g.benchmark(Refused(), 'mock-model')
        self.assertEqual(r['results'][0]['status'], 'failed')
        self.assertTrue(all(x['status'] == 'not_sent' for x in r['results'][1:]))

if __name__ == '__main__':
    unittest.main()
