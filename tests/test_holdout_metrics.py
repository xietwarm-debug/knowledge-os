import unittest
from unittest.mock import Mock

from sandbox.holdout_eval import evaluate, metrics


class HoldoutMetricsTests(unittest.TestCase):
    def test_missing_expected_link_counts_as_a_miss(self):
        vault = Mock()
        vault.propose.return_value = {'response': {'domain_ids': [], 'links': []}}
        case = {'id': 'one', 'record': '合成记录', 'acceptable_domains': [[]],
                'expected_targets': ['existing-target']}
        self.assertFalse(evaluate(vault, [case])[0]['links_ok'])

    def test_failed_record_contributes_false_negatives(self):
        cases = [{'id': i, 'acceptable_domains': [['D01']]} for i in ('ok', 'error')]
        results = [{'id': 'ok', 'domains': ['D01'], 'domain_ok': True, 'links_ok': True},
                   {'id': 'error', 'error': 'failed', 'domain_ok': False, 'links_ok': False}]
        self.assertEqual(metrics(results, cases)['micro_f1'], 0.667)
