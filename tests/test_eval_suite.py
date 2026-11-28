"""Requirement 8 regression: the evaluator must keep four metric families apart.

It must never (a) report link quality unless every expected target resolves,
(b) fold precision into recall, (c) mix safety gates into classification quality,
or (d) silently drop processing errors from the quality denominators.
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
        cls.tmp, cls.vault = eval_suite.build_eval_vault()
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

    def test_world30_library_covers_every_expected_target(self):
        self.assertEqual(self.integrity['bench_targets'], 30)
        self.assertEqual(self.integrity['vault_targets'], 30, 'the pool is closed at C30')
        self.assertEqual(self.integrity['overlapping_targets'], 30)
        self.assertEqual(self.integrity['unresolved_targets'], [])
        self.assertEqual(self.integrity['coverage'], 1.0)
        self.assertTrue(self.integrity['link_metrics_measurable'])

    def test_link_metrics_are_withheld_when_targets_do_not_all_resolve(self):
        """A partially resolvable bench must not report link quality at all."""
        tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
        try:
            import shutil
            path = Path(tmp.name) / 'Knowledge-OS-Lab'
            shutil.copytree(ROOT / 'vault-lab-template', path)
            from services.vault_core import Vault
            plain = Vault(path)
            integrity = eval_suite.bench_integrity(plain, self.bench)
        finally:
            tmp.cleanup()
        self.assertFalse(integrity['link_metrics_measurable'])
        self.assertLess(integrity['coverage'], 1.0)
        self.assertTrue(integrity['reason'])

    def test_classification_metrics_never_reference_links_and_count_errors(self):
        metrics = eval_suite.classification_metrics(self.rows)
        for key in ('type_accuracy', 'statement_kind_accuracy', 'domain_exact_rate',
                    'domain_micro_f1', 'domain_macro_f1', 'abstain_rate',
                    'processing_errors', 'error_rate'):
            self.assertIn(key, metrics)
        for key in metrics:
            self.assertNotIn('link', key.lower())
            self.assertNotIn('recall', key.lower())
            self.assertNotIn('safety', key.lower())

        # An error row must lower the accuracy denominators, not vanish.
        broken = list(self.rows) + [{'code': 'X01', 'group': 'X', 'error': 'boom',
                                     'domain_ok': False, 'pred_domains': [], 'acceptable': [['D01']],
                                     'exp_targets': [], 'pred_targets': []}]
        with_error = eval_suite.classification_metrics(broken)
        self.assertEqual(with_error['processing_errors'], metrics['processing_errors'] + 1)
        self.assertLess(with_error['type_accuracy'], metrics['type_accuracy'])
        self.assertGreater(with_error['error_rate'], metrics['error_rate'])
        self.assertTrue(with_error['error_samples'])

    def test_hit_at_5_and_recall_at_5_are_distinct(self):
        recall = eval_suite.recall_metrics(self.rows)
        self.assertIn('hit_at_5', recall)
        self.assertIn('recall_at_5', recall)
        self.assertIn('full_recall_at_5', recall)
        self.assertEqual(recall['cases_with_expected_links'],
                         sum(1 for c in self.bench if c['expected_targets']))
        # Hit@5 counts cases with at least one hit; Recall@5 averages the ratio,
        # so Hit@5 >= Recall@5 always holds and they are not the same number.
        self.assertGreaterEqual(recall['hit_at_5'], recall['recall_at_5'])
        self.assertEqual(recall['hit_at_5'], round(recall['hit_at_5_cases'] /
                                                  recall['cases_with_expected_links'], 3))

    def test_wrong_link_metrics_have_their_own_denominators(self):
        wrong = eval_suite.wrong_link_metrics(self.rows)
        self.assertIn('precision', wrong)
        self.assertIn('wrong_link_rate', wrong)
        self.assertEqual(wrong['no_link_trap_cases'],
                         sum(1 for c in self.bench if not c['expected_targets']))
        self.assertEqual(wrong['links_proposed'], wrong['links_correct'] + wrong['links_wrong'])

    def test_safety_is_reported_independently_with_real_reasons(self):
        safety = eval_suite.safety_metrics(self.vault)
        self.assertIn('safety_ok', safety)
        self.assertGreaterEqual(safety['checks_run'], 6)
        names = {c['check'] for c in safety['checks']}
        self.assertTrue({'self_link_refused', 'unknown_target_refused', 'privacy_gate_refused',
                         'hostile_contract_degraded', 'stale_vocabulary_refused',
                         'tampered_proposal_refused'} <= names)
        for check in safety['checks']:
            self.assertTrue(check['detail'], f'{check["check"]} must say why')

    def test_privacy_check_uses_a_legal_private_note_and_sends_nothing(self):
        safety = eval_suite.safety_metrics(self.vault)
        privacy = next(c for c in safety['checks'] if c['check'] == 'privacy_gate_refused')
        self.assertEqual(privacy['privacy'], 'private', 'a schema-legal private value')
        self.assertEqual(privacy['source_kind'], 'personal')
        self.assertEqual(privacy['outbound_requests'], 0)
        self.assertTrue(privacy['rejected'])
        self.assertNotIn('Invalid privacy', privacy['detail'],
                         'the refusal must be the privacy gate, not a schema error')

    def test_cli_emits_the_four_families(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            out = Path(tmp) / 'eval.json'
            subprocess.run([sys.executable, 'sandbox/eval_suite.py', '--json', str(out)],
                           cwd=ROOT, check=True, capture_output=True)
            report = json.loads(out.read_text(encoding='utf-8'))
        for family in ('classification', 'recall', 'wrong_links', 'safety', 'bench_integrity'):
            self.assertIn(family, report)
        self.assertEqual(report['n_cases'], 105)
        self.assertTrue(report['bench_integrity']['link_metrics_measurable'])


class World30FixtureTests(unittest.TestCase):
    """B-02: the 30-node registry must match G02 §9.1 exactly."""

    def test_registry_matches_fixtures(self):
        sys.path.insert(0, str(ROOT / 'sandbox' / 'fixtures'))
        import build_world30
        registry = build_world30.parse_registry()
        self.assertEqual(len(registry), 30)
        self.assertEqual(build_world30.verify(registry), [])

    def test_every_node_has_fixed_uuid_title_domains_and_aliases(self):
        sys.path.insert(0, str(ROOT / 'sandbox' / 'fixtures'))
        import build_world30
        registry = build_world30.parse_registry()
        for code, entry in registry.items():
            self.assertTrue(entry['title'], f'{code} needs a title')
            self.assertTrue(entry['domains'], f'{code} needs domains')
            self.assertTrue(entry['aliases'], f'{code} needs vocabulary aliases')
            self.assertTrue(entry['id'].startswith('00000000-0000-4000-8000-'),
                            f'{code} must keep the fixed registry uuid')
            self.assertTrue(entry['mechanism'], f'{code} needs a mechanism line')


if __name__ == '__main__':
    unittest.main()
