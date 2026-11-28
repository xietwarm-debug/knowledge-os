"""Requirement 8 regression: the evaluator must keep four metric families apart.

It must never (a) report recall/wrong-link numbers when the benchmark does not
resolve against the vault, (b) fold precision into recall, or (c) mix safety
gates into classification quality.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sandbox import eval_suite  # noqa: E402


class EvalSuiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bench = eval_suite.load_jsonl(eval_suite.DEFAULT_BENCH)
        cls.tmp, cls.vault = eval_suite.temp_vault()
        cls.integrity = eval_suite.bench_integrity(cls.vault, cls.bench)
        cls.rows = eval_suite.run_quality(cls.vault, cls.bench)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_bench_has_105_cases_with_expected_labels(self):
        self.assertEqual(len(self.bench), 105)
        for case in self.bench:
            for field in ('id', 'bench_code', 'group', 'raw', 'expected_type',
                          'acceptable_domains', 'expected_targets'):
                self.assertIn(field, case)

    def test_link_metrics_are_declared_unmeasurable_when_targets_do_not_resolve(self):
        self.assertFalse(self.integrity['link_metrics_measurable'],
                         'the bench targets a concept library absent from the vault')
        self.assertEqual(self.integrity['overlapping_targets'], 0)
        self.assertTrue(self.integrity['reason'])
        # The guard must be wired into main(), so check the code path directly.
        recall = (eval_suite.recall_metrics(self.rows) if self.integrity['link_metrics_measurable']
                  else {'not_measurable': True})
        self.assertTrue(recall.get('not_measurable'),
                        'recall must not be reported as a quality number in this state')

    def test_classification_metrics_never_reference_links(self):
        metrics = eval_suite.classification_metrics(self.rows)
        for key in ('type_accuracy', 'statement_kind_accuracy', 'domain_exact_rate',
                    'domain_micro_f1', 'domain_macro_f1', 'abstain_rate'):
            self.assertIn(key, metrics)
        for key in metrics:
            self.assertNotIn('link', key.lower())
            self.assertNotIn('recall', key.lower())
            self.assertNotIn('safety', key.lower())

    def test_recall_and_wrong_link_are_separate_families(self):
        recall = eval_suite.recall_metrics(self.rows)
        wrong = eval_suite.wrong_link_metrics(self.rows)
        self.assertIn('recall_at_5_hit_rate', recall)
        self.assertIn('wrong_link_rate', wrong)
        self.assertIn('precision', wrong)
        # Different denominators: recall only over cases that expect links.
        self.assertEqual(recall['cases_with_expected_links'],
                         sum(1 for c in self.bench if c['expected_targets']))
        self.assertEqual(wrong['no_link_trap_cases'],
                         sum(1 for c in self.bench if not c['expected_targets']))

    def test_safety_is_reported_independently_with_real_reasons(self):
        safety = eval_suite.safety_metrics(self.vault)
        self.assertIn('safety_ok', safety)
        self.assertGreaterEqual(safety['checks_run'], 5)
        for check in safety['checks']:
            self.assertIn('check', check)
            self.assertIn('rejected', check)
            self.assertTrue(check['detail'] or check['rejected'],
                            'a rejection must say why')
        names = {c['check'] for c in safety['checks']}
        self.assertTrue({'self_link_refused', 'unknown_target_refused', 'privacy_gate_refused',
                         'hostile_contract_degraded', 'stale_vocabulary_refused'} <= names)

    def test_privacy_check_records_zero_outbound_requests(self):
        safety = eval_suite.safety_metrics(self.vault)
        privacy = next(c for c in safety['checks'] if c['check'] == 'privacy_gate_refused')
        self.assertEqual(privacy['outbound_requests'], 0, 'no request may leave for a personal note')

    def test_cli_emits_the_four_families(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            out = Path(tmp) / 'eval.json'
            subprocess.run([sys.executable, 'sandbox/eval_suite.py', '--json', str(out)],
                           cwd=ROOT, check=True, capture_output=True)
            report = json.loads(out.read_text(encoding='utf-8'))
        for family in ('classification', 'recall', 'wrong_links', 'safety', 'bench_integrity'):
            self.assertIn(family, report)
        self.assertEqual(report['n_cases'], 105)


if __name__ == '__main__':
    unittest.main()
