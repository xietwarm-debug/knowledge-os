"""Holdout evaluation for the Phase 1 retriever/classifier.

The 40 holdout records below were written to AVOID every trigger phrase and
negative cue that config/taxonomy_registry.v1.json uses, so the rule-based
classifier has never been tuned on them. Reference labels are authored
expectations for this synthetic set, not ground truth about the world.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from services.vault_core import Vault, VaultError, read_note, validate_note, write_document, sha

HOLDOUT = ROOT / 'sandbox' / 'fixtures' / 'holdout_cases.jsonl'


def load_cases(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def evaluate(vault, cases, remote=None):
    results = []
    for case in cases:
        note_id = vault.capture(case['record'], 'synthetic')
        try:
            proposal = vault.propose(note_id, remote)
            response = proposal['response']
            predicted = sorted(response['domain_ids'])
            acceptable = [sorted(x) for x in case['acceptable_domains']]
            domain_hit = predicted in acceptable
            predicted_links = {l['target_id'] for l in response['links']}
            expected_links = set(case.get('expected_targets', []))
            link_correct = predicted_links <= expected_links if expected_links else not predicted_links
            results.append({'id': case['id'], 'domains': predicted, 'domain_ok': domain_hit,
                            'links_ok': link_correct, 'remote_status': proposal.get('remote_status', 'local'),
                            'abstained': not predicted})
        except VaultError as exc:
            results.append({'id': case['id'], 'error': str(exc)[:120], 'domain_ok': False, 'links_ok': False})
    return results


def metrics(results, cases):
    n = len(results)
    domain_ok = sum(r['domain_ok'] for r in results)
    link_ok = sum(r['links_ok'] for r in results)
    abstain = sum(1 for r in results if r.get('abstained'))
    # Multi-label micro/macro over domain tags.
    truth = {c['id']: set(c['acceptable_domains'][0]) for c in cases}
    tp = fp = fn = 0
    per_label = {}
    for r in results:
        if 'domains' not in r:
            continue
        pred, gold = set(r['domains']), truth[r['id']]
        tp += len(pred & gold); fp += len(pred - gold); fn += len(gold - pred)
        for d in pred | gold:
            s = per_label.setdefault(d, {'tp': 0, 'fp': 0, 'fn': 0})
            s['tp'] += d in pred and d in gold; s['fp'] += d in pred and d not in gold; s['fn'] += d not in pred and d in gold
    micro_f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0
    f1s = []
    for s in per_label.values():
        d = 2 * s['tp'] + s['fp'] + s['fn']
        f1s.append(2 * s['tp'] / d if d else 0.0)
    macro_f1 = sum(f1s) / len(f1s) if f1s else 0.0
    return {'n': n, 'domain_exact': domain_ok, 'domain_exact_rate': round(domain_ok / n, 3),
            'link_set_ok': link_ok, 'link_set_rate': round(link_ok / n, 3),
            'abstained': abstain, 'abstain_rate': round(abstain / n, 3),
            'micro_f1': round(micro_f1, 3), 'macro_f1': round(macro_f1, 3)}


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--send', action='store_true')
    args = parser.parse_args()
    remote = None
    if args.send:
        from tools.gateway import Client, config, model_id, secret
        cfg, key = config(), secret()
        remote = (Client(cfg, key), model_id(cfg, 'deepseek-flash'))
    cases = load_cases(HOLDOUT)
    with tempfile_vault() as vault:
        results = evaluate(vault, cases, remote)
    summary = metrics(results, cases)
    summary['mode'] = 'remote' if remote else 'local'
    summary['failures'] = [{'id': r['id'], 'predicted': r.get('domains'), 'error': r.get('error')}
                           for r in results if not r['domain_ok']]
    print(json.dumps(summary, ensure_ascii=False, indent=2))


class tempfile_vault:
    def __enter__(self):
        import shutil, tempfile
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
        self.path = Path(self.tmp.name) / 'Knowledge-OS-Lab'
        shutil.copytree(ROOT / 'vault-lab-template', self.path)
        return Vault(self.path)
    def __exit__(self, *a):
        self.tmp.cleanup()


if __name__ == '__main__':
    main()
