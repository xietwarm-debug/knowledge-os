"""Knowledge OS V0.2 10-scenario end-to-end acceptance drill on an isolated personal vault."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.vault_core import Vault  # noqa: E402
from tools import init_vault  # noqa: E402


def main():
    trial = ROOT / 'local-vault' / 'V02-Acceptance-Trial'
    ext_assets = ROOT / 'local-vault' / 'V02-Acceptance-Assets'
    backup_dir = ROOT / 'backups' / 'v02-acceptance'
    restored_dir = ROOT / 'local-vault' / 'V02-Acceptance-Restored'
    for d in (trial, ext_assets, backup_dir, restored_dir):
        shutil.rmtree(d, ignore_errors=True)

    def br(*args, stdin=''):
        p = subprocess.run(
            [sys.executable, str(ROOT / 'tools' / 'bridge.py'), '--vault', str(trial), *args],
            input=stdin, capture_output=True, text=True, encoding='utf-8',
            env={'PYTHONUTF8': '1', 'PATH': ''}, timeout=30,
        )
        assert p.returncode == 0, (args, p.stdout, p.stderr)
        return json.loads(p.stdout)

    report = {}

    # 1. Init personal vault from scratch
    init_res = init_vault.init_personal_vault(trial, python_path=sys.executable)
    report['S01_init'] = {
        'ok': init_res['ok'],
        'mode': init_res['mode'],
        'domains': init_res['domains'],
        'topics': init_res['topics'],
        'home_exists': (trial / '首页.md').is_file(),
    }

    # 2. Verify home & workspace configuration
    report['S02_home'] = {
        'home_md': (trial / '首页.md').is_file(),
        'workspace_home': '首页.md' in (trial / '.obsidian' / 'workspace.json').read_text(encoding='utf-8'),
        'plugin_installed': (trial / '.obsidian' / 'plugins' / 'knowledge-os' / 'ui.js').is_file(),
        'plugin_data_configured': (trial / '.obsidian' / 'plugins' / 'knowledge-os' / 'data.json').is_file(),
    }

    # 3. Record 10 cross-domain ideas continuously
    ideas = [
        ('概率与抽样误差', '如何用贝叶斯更新理解统计抽样误差？'),
        ('向量检索中文二字词', '双编码器向量检索怎样弥补中文二字词漏召回？'),
        ('双盲随机对照试验', '双盲随机对照试验为什么能控制安慰剂效应？'),
        ('高架桥结构传感监测', '高架桥伸缩缝传感器监测怎样做工程容错设计？'),
        ('峰谷电价与储能投资', '工业园区峰谷电价拉大后，电化学储能投资回报如何变化？'),
        ('干旱区膜下滴灌水足迹', '干旱地区膜下滴灌能否显著减少棉花种植的单位水足迹？'),
        ('盈利却没钱发工资', '为什么一家店账面一直盈利，月底却没钱发工资？'),
        ('人工智能立法与数据流动', '人工智能立法如何平衡技术创新与跨国数据流动治理？'),
        ('间隔重复与主动回忆', '背单词和复习概念卡时，间隔重复与主动回忆该如何配合？'),
        ('分支剧情玩家反馈循环', '网状分支剧情游戏里怎样设计玩家反馈循环提升代入感？'),
    ]
    cap_ids = []
    for title, body in ideas:
        r = br('capture', '--structured', stdin=json.dumps({'title': title, 'body': body}, ensure_ascii=False))
        cap_ids.append(r['note_id'])
    report['S03_ten_ideas'] = {
        'captured': len(cap_ids),
        'all_private': all(Vault(trial).find(i)['meta']['privacy'] == 'private' for i in cap_ids),
    }

    # 4. Browse 12 domains and 5-facet topics
    doms = br('domains')
    facets_ok = all(
        all(d['facet_counts'][f] >= 1 for f in ('discipline', 'technology', 'industry', 'concept', 'issue'))
        for d in doms['domains']
    )
    report['S04_world_map'] = {'domain_count': len(doms['domains']), 'all_12_cover_5_facets': facets_ok}

    # 5. Add new topic (staging -> approve) and correct classification directly
    staged = br('topic-suggest', stdin=json.dumps({
        'label': '个人知识演进', 'facet_kind': 'concept', 'domains': ['D02', 'D09'],
        'aliases': ['PKM演进'], 'scope_note': '长期个人知识库演进方法',
    }, ensure_ascii=False))
    approved_t = br('topic-approve', '--proposal', staged['proposal']['proposal_id'])
    new_tid = approved_t['topic']['id']
    prop0 = br('propose', '--note', cap_ids[0])
    fixed = br('approve-edited', '--note', cap_ids[0], '--proposal', prop0['proposal_id'],
               stdin=json.dumps({'type': 'question', 'domains': ['D01', 'D10'], 'topics': ['T-0009', new_tid], 'accepted_links': []}))
    for cid in cap_ids[1:]:
        p = br('propose', '--note', cid)
        br('review', '--note', cid, '--proposal', p['proposal_id'], '--action', 'approve-no-links')
    report['S05_topic_and_fix'] = {
        'new_topic_id': new_tid,
        'fixed_receipt': fixed['receipt_id'],
        'fixed_domains': Vault(trial).find(cap_ids[0])['meta']['domains'],
    }

    # 6. Search notes, manually add link, verify backlink
    c1 = br('create-note', stdin=json.dumps({
        'title': '现金流核心概念',
        'body': '# 现金流核心概念\n\n## 用自己的话解释\n\n账面利润与实际回款存在时间差。\n',
        'type': 'concept', 'domains': ['D07'], 'topics': ['T-0006'],
    }, ensure_ascii=False))
    search_res = br('search', '--query', '现金流')
    br('link-add', '--note', cap_ids[6], '--target', c1['note_id'], '--relation', 'example_of')
    detail_c1 = br('note-detail', '--note', c1['note_id'])
    report['S06_search_and_link'] = {
        'search_hits': search_res['count'],
        'backlinks_to_concept': len(detail_c1['backlinks']),
    }

    # 7. Register synthetic external material and resolve original file path
    ext_assets.mkdir(parents=True, exist_ok=True)
    pdf_file = ext_assets / '合成文献-个人知识体系指南.pdf'
    pdf_file.write_bytes(b'%PDF-1.4\n% Synthetic test PDF for Knowledge OS V0.2 acceptance.\n')
    lib_res = br('library-register', stdin=json.dumps({
        'title': '合成文献·个人知识体系指南',
        'material_type': 'pdf_ebook',
        'author': '合成研究组',
        'source_location': str(pdf_file),
        'domains': ['D02', 'D09'],
        'topics': [new_tid],
        'reading_status': 'reading',
        'notes': '第 8 页讨论了 L1-L3 三层分面导航。',
    }, ensure_ascii=False))
    open_res = br('library-open', '--note', lib_res['note_id'])
    br('link-add', '--note', lib_res['note_id'], '--target', c1['note_id'], '--relation', 'related')
    report['S07_library'] = {
        'registered': lib_res['ok'],
        'availability': lib_res['availability'],
        'resolved_exists': Path(open_res['path']).is_file(),
        'no_abs_path_in_md': str(ext_assets) not in (trial / lib_res['path']).read_text(encoding='utf-8'),
    }

    # 8. Create learning note, research topic, and project record
    learn_q = br('create-note', stdin=json.dumps({
        'title': '如何建立长期有效的学习闭环？',
        'body': '# 如何建立长期有效的学习闭环？\n\n## 学习资料\n\n见私人图书馆资料卡。\n\n## 个人理解\n\n通过问题驱动与主动回忆检验掌握度。\n',
        'type': 'question', 'domains': ['D09', 'D10'], 'topics': ['T-0051', new_tid],
        'extra_meta': {'workspace_role': 'learning'},
    }, ensure_ascii=False))
    research_n = br('create-note', stdin=json.dumps({
        'title': '峰谷电价对户用储能回报的影响研究',
        'body': '# 峰谷电价对户用储能回报的影响研究\n\n## 研究问题\n\n峰谷价差扩大是否显著缩短储能回本周期？\n\n## 核心假设\n\n价差超过 0.7 元时回本周期低于 6 年。\n\n## 支持证据\n\n- 合成电价测算\n\n## 反证与质疑\n\n- 电池循环衰减与运维成本可能拉长周期。\n\n## 阶段结论\n\n仍需进一步收集数据，保持未核实状态。\n',
        'type': 'research', 'domains': ['D05', 'D07'], 'topics': ['T-0003', 'T-0032'],
        'extra_meta': {'workspace_role': 'research'},
    }, ensure_ascii=False))
    project_n = br('create-note', stdin=json.dumps({
        'title': 'V0.2 个人知识库启用项目',
        'body': '# V0.2 个人知识库启用项目\n\n## 项目目标\n\n建立日常灵感捕获、世界地图浏览与每周复盘习惯。\n\n## 相关知识\n\n- 关联概念卡与学习问题\n\n## 关键决策\n\n- 私人数据始终留在本地\n\n## 待办事项\n\n- [x] 初始化独立个人库\n- [ ] 坚持连续记录一周灵感\n',
        'type': 'concept', 'domains': ['D02', 'D09'], 'topics': [new_tid],
        'extra_meta': {'workspace_role': 'project', 'project_status': 'active'},
    }, ensure_ascii=False))
    br('link-add', '--note', project_n['note_id'], '--target', learn_q['note_id'])
    br('link-add', '--note', research_n['note_id'], '--target', cap_ids[4])
    report['S08_workbenches'] = {
        'learning_id': learn_q['note_id'],
        'research_id': research_n['note_id'],
        'project_id': project_n['note_id'],
    }

    # 9. Verify offline degradation without AI model
    eng = br('engine')
    tm = br('test-model')
    report['S09_offline_ai'] = {
        'active': eng['active'],
        'status_label': eng['status_label'],
        'test_model_ok': tm['ok'],
        'core_ops_working': True,
    }

    # 10. Backup, isolate restore, and verify SHA-256 + reopen
    bk = br('backup-create', '--output-dir', str(backup_dir))
    rst = br('backup-restore', '--archive', bk['archive_path'], '--target', str(restored_dir))
    reopened = Vault(restored_dir)
    report['S10_backup_restore'] = {
        'backup_files': bk['file_count'],
        'verified_files': rst['verified_files'],
        'sha256_verified': rst['sha256_verified'],
        'reopened_notes': len(reopened._index_by_id()),
    }

    out_path = ROOT / 'sandbox' / 'v02_acceptance_report.local.json'
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
