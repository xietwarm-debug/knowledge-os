import copy
import unittest
from sandbox import verify_research as v


class SandboxContractTests(unittest.TestCase):
    def setUp(self):
        self.candidate = v.Candidate('11111111-1111-4111-8111-111111111111', 'title', (), ('D01',), 'r1')
        self.index = {self.candidate.id: self.candidate}
        self.current = {'id': '22222222-2222-4222-8222-222222222222', 'raw': 'raw', 'privacy': 'synthetic'}
        self.origin = {'input_hash': v.digest(b'raw'),
                       'source_revision': v.digest(v.json.dumps(self.current, sort_keys=True).encode('utf-8')),
                       'candidates': {self.candidate.id: 'r1'}}
        self.response = {'suggested_title': 'raw', 'type': 'idea', 'domain_ids': [], 'topic_suggestions': [],
                         'verification': 'unverified', 'statement_kind': 'unspecified', 'links': []}

    def test_empty_links_still_reject_missing_snapshot_candidate(self):
        origin = copy.deepcopy(self.origin)
        origin['candidates']['33333333-3333-4333-8333-333333333333'] = 'r2'
        with self.assertRaisesRegex(ValueError, 'missing target'):
            v.approval_decision(self.current, self.current, origin, self.response, self.index, {})

    def test_empty_links_reject_changed_unused_candidate(self):
        origin = copy.deepcopy(self.origin)
        origin['candidates'][self.candidate.id] = 'stale'
        with self.assertRaisesRegex(ValueError, 'revision changed'):
            v.approval_decision(self.current, self.current, origin, self.response, self.index, {})


if __name__ == '__main__':
    unittest.main()
