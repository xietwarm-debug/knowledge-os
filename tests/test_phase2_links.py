import unittest

from sandbox.phase2_links import evaluate
from sandbox.holdout_eval import tempfile_vault


class LinkWorkflowTests(unittest.TestCase):
    def test_distinctive_alias_without_controlled_topic(self):
        with tempfile_vault() as vault:
            path = vault.root / 'Sources/合成课程·交通流模拟.md'
            text = path.read_text(encoding='utf8')
            text = text.replace('schema_version:', 'aliases: ["合成车流讲座"]\nschema_version:', 1)
            path.write_text(text, encoding='utf8')
            found = vault.recall('我想复习合成车流讲座。', None)
            self.assertEqual([vault.find(i)['path'] for i in found], [path])
            other = vault.root / 'Sources/合成论文·水分活度综述.md'
            other.write_text(other.read_text(encoding='utf8').replace(
                'schema_version:', 'aliases: ["合成车流讲座"]\nschema_version:', 1), encoding='utf8')
            self.assertEqual(vault.recall('我想复习合成车流讲座。', None), [])

    def test_registered_target_paths_after_approval(self):
        result = evaluate()
        for row in result['rows']:
            with self.subTest(query=row['query']):
                self.assertEqual(row['resolved'], row['expected'])
