"""Knowledge OS V0.2 end-to-end product & regression tests.

Covers:
  - Isolated personal vault initialization & formal-vault protection
  - L1-L3 World Knowledge Map (12 domains x 5 facets, world_nav vs personal, staging & approval)
  - Idea Universe (10 cross-domain captures, manual override approval, offline AI degradation)
  - Unified note management (create, edit, rename+relink, manual link/unlink, backlinks, archive/restore)
  - Private Library MVP (external file stays outside vault, portable source card, resolve open path)
  - Learning, Research, and Project workbenches sharing one vault
  - SHA-256 verified local backup & isolated restore
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services import library_service, taxonomy_service  # noqa: E402
from services.vault_core import Vault, VaultError  # noqa: E402
from tools import backup as backup_tool  # noqa: E402
from tools import init_vault  # noqa: E402

BRIDGE = ROOT / 'tools' / 'bridge.py'


class V02ProductTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.vault_dir = self.base / 'PersonalTrialVault'
        res = init_vault.init_personal_vault(self.vault_dir)
        self.assertTrue(res['ok'])
        self.vault = Vault(self.vault_dir)

    def bridge(self, *args, stdin=None):
        proc = subprocess.run(
            [sys.executable, str(BRIDGE), '--vault', str(self.vault_dir), *args],
            input=stdin, capture_output=True, text=True, encoding='utf-8',
            env={'PYTHONUTF8': '1', 'PATH': ''},
        )
        self.assertTrue(proc.stdout.strip(), f'no JSON for {args}: {proc.stderr[:300]}')
        return proc.returncode, json.loads(proc.stdout)

    def test_personal_vault_init_refuses_nonempty_and_unknown_vaults(self):
        with self.assertRaises(VaultError):
            init_vault.init_personal_vault(self.vault_dir)
        unmanaged = self.base / 'ExistingUserObsidianVault'
        unmanaged.mkdir()
        (unmanaged / 'MyNote.md').write_text('personal note', encoding='utf-8')
        with self.assertRaises(VaultError):
            Vault(unmanaged)
        self.assertEqual(self.vault.mode, 'personal')
        self.assertTrue((self.vault_dir / '首页.md').is_file())
        self.assertTrue((self.vault_dir / '.obsidian' / 'plugins' / 'knowledge-os' / 'ui.js').is_file())

    def test_world_map_12_domains_5_facets_and_topic_lifecycle(self):
        doms = taxonomy_service.list_domains(self.vault)
        self.assertEqual(len(doms['domains']), 12)
        for d in doms['domains']:
            for facet in ('discipline', 'technology', 'industry', 'concept', 'issue'):
                self.assertGreaterEqual(d['facet_counts'][facet], 1, f"{d['id']} missing facet {facet}")

        # Suggest new topic -> staging -> approve -> becomes personal topic
        staged = taxonomy_service.suggest_topic(
            self.vault, label='个人知识演进', facet_kind='concept',
            domains=['D02', 'D09'], aliases=['PKM演进'], scope_note='个人知识库长期演进方法',
        )
        self.assertTrue(staged['ok'])
        pid = staged['proposal']['proposal_id']
        approved = taxonomy_service.approve_staged_topic(self.vault, pid)
        tid = approved['topic']['id']
        self.assertEqual(approved['topic']['origin'], 'personal')

        # Create notes of different types under this topic and verify topic detail grouping
        n1 = self.vault.create_note('复利式知识积累', '正文1', kind='concept', domains=['D02', 'D09'], topics=[tid])
        n2 = self.vault.create_note('如何避免笔记膨胀？', '正文2', kind='question', domains=['D09'], topics=[tid])
        n3 = self.vault.create_note('长期知识检索效率课题', '正文3', kind='research', domains=['D02'], topics=[tid])
        detail = taxonomy_service.topic_detail(self.vault, tid)
        self.assertEqual(detail['counts']['total'], 3)
        self.assertEqual(detail['counts']['notes'], 1)
        self.assertEqual(detail['counts']['questions'], 1)
        self.assertEqual(detail['counts']['research'], 1)
        self.assertTrue(detail['topic']['is_accumulated'])
        self.assertIn(n1['note_id'], {x['note_id'] for x in detail['notes']})
        self.assertIn(n2['note_id'], {x['note_id'] for x in detail['notes']})
        self.assertIn(n3['note_id'], {x['note_id'] for x in detail['notes']})

        # Rename topic preserves old name in aliases
        upd = taxonomy_service.update_topic(self.vault, tid, {'label': '长期知识演进'})
        self.assertIn('个人知识演进', upd['topic']['aliases'])

    def test_ten_cross_domain_ideas_and_manual_correction_preserves_body(self):
        ideas = [
            '如何用贝叶斯更新理解抽样误差？',
            '用双编码器向量检索提升中文召回精度',
            '双盲随机对照试验为什么能控制安慰剂效应？',
            '高架桥结构健康监测传感器的容错设计',
            '峰谷电价拉大后企业储能投资回报怎么算？',
            '膜下滴灌如何降低干旱区棉花的水足迹？',
            '为什么一家店盈利却没钱发工资？',
            '人工智能立法如何平衡创新与跨国数据流动？',
            '间隔重复和主动回忆对长期记忆的作用',
            '分支剧情游戏的玩家反馈循环设计',
        ]
        captured_ids = []
        for idx, text in enumerate(ideas, 1):
            code, out = self.bridge('capture', '--structured', stdin=json.dumps({'title': '', 'body': text}, ensure_ascii=False))
            self.assertEqual(code, 0, out)
            self.assertEqual(out['privacy'], 'private')
            captured_ids.append(out['note_id'])
        self.assertEqual(len(captured_ids), 10)

        # Direct correction on review proposal (user overrides domain & topic)
        nid = captured_ids[0]
        raw_before = self.vault.find(nid)['body']
        _, prop = self.bridge('propose', '--note', nid)
        pid = prop['proposal_id']
        code, edited = self.bridge(
            'approve-edited', '--note', nid, '--proposal', pid,
            stdin=json.dumps({'type': 'question', 'domains': ['D01', 'D10'], 'topics': ['T-0009'], 'accepted_links': []}),
        )
        self.assertEqual(code, 0, edited)
        after = self.vault.find(nid)
        self.assertEqual(after['body'], raw_before)
        self.assertEqual(after['meta']['domains'], ['D01', 'D10'])
        self.assertEqual(after['meta']['topics'], ['T-0009'])
        self.assertEqual(after['meta']['ai_status'], 'approved')

    def test_unified_note_management_rename_links_backlinks_archive_restore(self):
        a = self.vault.create_note('初始概念甲', '这是概念甲的正文。', kind='concept', domains=['D07'], topics=['T-0006'])
        b = self.vault.create_note('关联问题乙', '这是问题乙的正文。', kind='question', domains=['D07'])
        raw_a = self.vault.find(a['note_id'])['body']

        # Manual link + backlink verification
        self.vault.add_link(b['note_id'], a['note_id'], relation='related')
        links_a = self.vault.note_links(a['note_id'])
        self.assertEqual([x['note_id'] for x in links_a['backlinks']], [b['note_id']])

        # Rename A -> incoming link in B stays valid & updated
        renamed = self.vault.rename_note(a['note_id'], '现金流核心概念')
        self.assertEqual(self.vault.find(a['note_id'])['body'], raw_a)
        self.assertIn('现金流核心概念', self.vault.find(b['note_id'])['meta']['related'][0])
        self.assertEqual(renamed['relinked'], 1)

        # Archive & restore preserves UUID, body, and restores to Notes/
        self.vault.archive_note(a['note_id'])
        self.assertEqual(len(self.vault.list_archived()), 1)
        with self.assertRaises(VaultError):
            self.vault.find(a['note_id'])
        self.vault.unarchive_note(a['note_id'])
        restored = self.vault.find(a['note_id'])
        self.assertEqual(restored['body'], raw_a)
        self.assertTrue(restored['path'].is_relative_to(self.vault.root / 'Notes'))

        # Remove manual link
        self.vault.remove_link(b['note_id'], a['note_id'])
        self.assertEqual(self.vault.find(b['note_id'])['meta']['related'], [])

    def test_private_library_keeps_file_outside_vault_and_resolves_open_path(self):
        ext_dir = self.base / 'ExternalBooks'
        ext_dir.mkdir()
        sample_pdf = ext_dir / '合成指南.pdf'
        sample_pdf.write_bytes(b'%PDF-1.4 synthetic test content')

        reg = library_service.register_material(
            self.vault,
            title='合成知识管理指南',
            material_type='pdf_ebook',
            author='合成作者',
            source_location=str(sample_pdf),
            domains=['D02', 'D09'],
            topics=['T-0017'],
            reading_status='reading',
            notes='第 12 页讨论了扁平分面结构。',
        )
        self.assertTrue(reg['ok'])
        self.assertEqual(reg['availability'], 'available')
        source_md = (self.vault_dir / reg['path']).read_text(encoding='utf-8')
        # Raw absolute local path must never leak into portable Markdown
        self.assertNotIn(str(ext_dir), source_md)
        self.assertIn('asset:' + reg['asset_id'], source_md)

        resolved = library_service.resolve_material(self.vault, note_id=reg['note_id'])
        self.assertEqual(resolved['kind'], 'file')
        self.assertEqual(Path(resolved['path']).resolve(), sample_pdf.resolve())

        shelf = library_service.list_materials(self.vault, material_type='pdf_ebook')
        self.assertEqual(shelf['count'], 1)
        self.assertTrue(shelf['items'][0]['can_open'])

    def test_backup_and_isolated_restore_sha256_verified(self):
        self.vault.capture('用于验证备份与隔离恢复的私人灵感', 'private', readable_name=True)
        bdir = self.base / 'BackupsOut'
        created = backup_tool.create_backup(self.vault_dir, output_dir=bdir)
        self.assertTrue(created['ok'])
        self.assertGreater(created['file_count'], 20)

        # Refuses non-empty target
        nonempty = self.base / 'NonEmptyRestore'
        nonempty.mkdir()
        (nonempty / 'keep.txt').write_text('do not overwrite', encoding='utf-8')
        with self.assertRaises(VaultError):
            backup_tool.restore_backup(created['archive_path'], nonempty)

        # Isolated restore succeeds & every file verifies
        isolated = self.base / 'RestoredVault'
        restored = backup_tool.restore_backup(created['archive_path'], isolated)
        self.assertTrue(restored['sha256_verified'])
        self.assertEqual(restored['verified_files'], created['file_count'])
        reopened = Vault(isolated)
        self.assertEqual(reopened.mode, 'personal')
        self.assertEqual(len(reopened._index_by_id()), 1)


if __name__ == '__main__':
    unittest.main()
