"""Run the local linking pipeline against a disposable seeded vault."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sandbox.holdout_eval import tempfile_vault


CASES = [
    ('positive', '回款账期又拉长了。', ['Notes/现金流.md']),
    ('positive', '旧文中说的周转资金需要多少？', ['Notes/现金流.md']),
    ('positive', '用余弦相似度查找接近的句子。', ['Notes/向量检索.md']),
    ('positive', '把食堂剩菜量按周统计。', ['Notes/食物浪费.md']),
    ('positive', '冷藏车温控报警后如何交接？', ['Notes/冷链物流.md']),
    ('positive', '电网调峰会怎样影响峰谷电价？', ['Notes/电力供应.md', 'Notes/能源经济学.md']),
    ('positive', '想再看《合成课程·交通流模拟》里的路口动画。', ['Sources/合成课程·交通流模拟.md']),
    ('positive', '阅读《合成论文·水分活度综述》后重新设计实验。', ['Sources/合成论文·水分活度综述.md']),
    ('hard_negative', '展览作品《冷链》的画框要多宽？', []),
    ('hard_negative', '油画的冷链配色该如何调整？', []),
    ('hard_negative', '明信片上写着 raining today。', []),
    ('hard_negative', '英语练习：这句话里的 chair 是名词吗？', []),
    ('no_target', '木刻印章应该用哪种纸试印？', []),
    ('no_target', '记录今天听到的一段方言。', []),
    ('no_target', '比较两种花盆的釉色。', []),
]


def evaluate():
    rows = []
    with tempfile_vault() as v:
        for kind, text, expected in CASES:
            nid = v.capture(text, 'private')
            proposal = v.propose(nid)
            ids = [x['target_id'] for x in proposal['response']['links']]
            proposed = sorted(v.find(i)['path'].relative_to(v.root).as_posix() for i in ids)
            v.approve(nid, accepted=ids, proposal_id=proposal['proposal_id'])
            resolved = sorted(v.resolve_link(link).relative_to(v.root).as_posix()
                              for link in v.find(nid)['meta'].get('related', []))
            assert proposed == resolved, 'approved path differs from suggested path'
            rows.append(dict(kind=kind, query=text, expected=sorted(expected), resolved=resolved))
    tp = sum(len(set(r['expected']) & set(r['resolved'])) for r in rows)
    predicted = sum(len(r['resolved']) for r in rows)
    gold = sum(len(r['expected']) for r in rows)
    return dict(matches=tp, predicted=predicted, gold=gold,
                precision=tp/predicted if predicted else 0, recall=tp/gold, rows=rows)


if __name__ == '__main__':
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
