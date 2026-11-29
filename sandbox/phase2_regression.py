"""Build and execute the R01/capture regression corpus against the local engine."""
import json
import re
import unicodedata
from pathlib import Path

from holdout_eval import ROOT, tempfile_vault


def corpus():
    cases = {}

    def add(source, raw, labels, forbidden=()):
        key = ''.join(c for c in unicodedata.normalize('NFKC', raw).casefold() if c.isalnum())
        case = cases.setdefault(key, {'raw': raw, 'references': []})
        case['references'].append({'source': source, 'acceptable': labels,
                                   'forbidden': list(forbidden)})

    report = ROOT / 'docs/gemini/R01_WORLD_KNOWLEDGE_TAXONOMY.md'
    ids = []
    for line in report.read_text(encoding='utf-8').splitlines():
        match = re.match(r'^\| \*\*(S\d\d)\*\*', line)
        if not match:
            continue
        source = match[1]
        ids.append(source)
        _, _, raw, _, domain, _, _ = (v.strip() for v in line.strip('|').split('|'))
        if source == 'S53':
            # A tool mention alone cannot establish the computing domain.
            add(source, raw.strip('*'), None, ['D02'])
        else:
            labels = [json.loads(re.search(r'`(\[[^\]]*\])`', domain)[1])]
            if source == 'S50':
                labels.append(['D07', 'D02'])
            add(source, raw.strip('*'), labels)
    assert ids == [f'S{i:02}' for i in range(1, 57)]
    old = (ROOT / 'sandbox/fixtures/capture_cases.jsonl').read_text(encoding='utf-8').splitlines()
    assert len(old) == 26
    for line in old:
        case = json.loads(line)
        add(case['id'], case['raw'], case['acceptable_domains'])
    # New synthetic controls: absence of context, explicit domains, and tool as background.
    for source, raw, domains in [
        ('E01', '留个位置，周日再补充细节。', []),
        ('E02', '这段独白的停顿怎样影响舞台叙事节奏？', ['D12']),
        ('E03', '用电子表格记录的租赁合同中违约条款是否有效？', ['D08']),
        ('E04', '为什么同一批番茄在低温下成熟得更慢？', ['D06']),
        ('E05', '如何证明这个有限群的每个子群都是正规子群？', ['D01']),
        ('E06', '如何为这家店确定应收账款的坏账准备？', ['D07']),
    ]:
        add(source, raw, [domains])
    assert len(cases) >= 80
    return list(cases.values())


def run():
    cases = corpus()
    with tempfile_vault() as vault:
        for case in cases:
            note = vault.capture(case['raw'], 'synthetic')
            proposal = vault.propose(note)
            domains = proposal['response']['domain_ids']
            case['predicted'] = domains
            for ref in case['references']:
                ref['passed'] = (not set(domains).intersection(ref['forbidden'])
                                 and (ref['acceptable'] is None or
                                      any(set(domains) == set(s) for s in ref['acceptable'])))
            case['passed'] = all(r['passed'] for r in case['references'])
    return {'mode': 'local_rules', 'inputs': sum(len(c['references']) for c in cases),
            'unique': len(cases), 'passed': sum(c['passed'] for c in cases), 'cases': cases}


if __name__ == '__main__':
    result = run()
    (Path(__file__).parent / 'phase2_regression_results.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print({k: v for k, v in result.items() if k != 'cases'})
