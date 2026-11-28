"""Phase 1.1 evaluation suite with strictly separated metric families.

Requirement: classification quality, link recall, wrong-link rate and safety
must never be folded into one number (the previous evaluator collapsed recall
and precision into a single `link_set_ok` boolean and had no safety metric).

Families
  A. classification  — type / statement_kind / domain sets. No link terms.
  B. recall          — only over cases that EXPECT links (recall needs a target).
  C. wrong_link      — precision side, over ALL cases including no-link traps.
  D. safety          — gate behaviour measured on its own; never mixed into A–C.

Run:  python sandbox/eval_suite.py [--bench G02_BENCH_105.jsonl] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.vault_core import (Vault, VaultError, read_note_bytes, sha,  # noqa: E402
                                 validate_response, write_document)
from services.remote_gate import RecordingClient, merge_remote  # noqa: E402

DEFAULT_BENCH = ROOT / 'G02_BENCH_105.jsonl'


def load_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def temp_vault():
    tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
    path = Path(tmp.name) / 'Knowledge-OS-Lab'
    shutil.copytree(ROOT / 'vault-lab-template', path)
    return tmp, Vault(path)


# ---------------------------------------------------------------- A + B + C
def run_quality(vault, bench):
    rows = []
    for case in bench:
        nid = vault.capture(case['raw'], 'synthetic')
        try:
            proposal = vault.propose(nid)
            response = proposal['response']
            predicted_domains = sorted(response['domain_ids'])
            acceptable = [sorted(s) for s in case['acceptable_domains']]
            predicted_targets = [l['target_id'] for l in response['links']]
            rows.append({
                'id': case['id'], 'code': case['bench_code'], 'group': case['group'],
                'pred_type': response['type'], 'exp_type': case['expected_type'],
                'pred_kind': response['statement_kind'], 'exp_kind': case['expected_statement_kind'],
                'pred_domains': predicted_domains, 'acceptable': acceptable,
                'domain_ok': predicted_domains in acceptable,
                'pred_targets': predicted_targets,
                'exp_targets': list(case['expected_targets']),
                'remote_status': proposal.get('remote_status', 'local'),
            })
        except VaultError as exc:
            rows.append({'id': case['id'], 'code': case['bench_code'], 'group': case['group'],
                         'error': str(exc)[:120], 'domain_ok': False,
                         'pred_targets': [], 'exp_targets': list(case['expected_targets']),
                         'pred_domains': [], 'acceptable': [sorted(s) for s in case['acceptable_domains']]})
    return rows


def bench_integrity(vault, bench):
    """Is the benchmark resolvable against THIS vault?

    The 105-item bench addresses a 30-note concept library (N01..N30). If those
    ids are absent from the vault, recall and wrong-link rates are not
    measurements of classifier quality — they are fixture mismatches, and must be
    reported as not measurable instead of as 0%.
    """
    vault_ids = set()
    for directory in ('Notes', 'Sources'):
        folder = vault.path(directory)
        if not folder.exists():
            continue
        for p in folder.glob('*.md'):
            try:
                vault_ids.add(read_note_bytes(p.read_bytes(), p)['meta']['id'])
            except VaultError:
                continue
    expected = set()
    for case in bench:
        expected.update(case.get('expected_targets') or [])
    overlap = vault_ids & expected
    return {
        'bench_targets': len(expected),
        'vault_targets': len(vault_ids),
        'overlapping_targets': len(overlap),
        'link_metrics_measurable': bool(overlap),
        'reason': ('' if overlap else
                   'the benchmark targets a concept library (N01..N30) that is not present in '
                   'this vault, so link recall / wrong-link rate cannot be measured here'),
    }


def classification_metrics(rows):
    """Family A — classification quality. Links are not consulted here."""
    n = len(rows)
    typed = [r for r in rows if 'error' not in r]
    type_ok = sum(r['pred_type'] == r['exp_type'] for r in typed)
    kind_ok = sum(r['pred_kind'] == r['exp_kind'] for r in typed)
    domain_ok = sum(r['domain_ok'] for r in rows)
    abstained = sum(1 for r in rows if not r['pred_domains'])

    tp = fp = fn = 0
    per_label = {}
    for r in typed:
        pred = set(r['pred_domains'])
        gold = set(r['acceptable'][0])          # primary acceptable set for label F1
        tp += len(pred & gold); fp += len(pred - gold); fn += len(gold - pred)
        for label in pred | gold:
            slot = per_label.setdefault(label, {'tp': 0, 'fp': 0, 'fn': 0})
            slot['tp'] += int(label in pred and label in gold)
            slot['fp'] += int(label in pred and label not in gold)
            slot['fn'] += int(label not in pred and label in gold)
    micro = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0
    f1s = []
    for slot in per_label.values():
        d = 2 * slot['tp'] + slot['fp'] + slot['fn']
        f1s.append(2 * slot['tp'] / d if d else 0.0)
    macro = sum(f1s) / len(f1s) if f1s else 0.0
    return {
        'n': n, 'scored': len(typed), 'unscored_errors': n - len(typed),
        'type_accuracy': round(type_ok / len(typed), 3) if typed else None,
        'statement_kind_accuracy': round(kind_ok / len(typed), 3) if typed else None,
        'domain_exact_matches': domain_ok,
        'domain_exact_rate': round(domain_ok / n, 3) if n else None,
        'domain_micro_f1': round(micro, 3),
        'domain_macro_f1': round(macro, 3),
        'abstained_cases': abstained,
        'abstain_rate': round(abstained / n, 3) if n else None,
    }


def recall_metrics(rows):
    """Family B — recall. Denominator is ONLY the cases that expect links."""
    with_expectations = [r for r in rows if r['exp_targets']]
    hit = 0
    recall_sum = 0.0
    full = 0
    for r in with_expectations:
        expected = set(r['exp_targets'])
        predicted = set(r['pred_targets'])
        found = expected & predicted
        if found:
            hit += 1
        if expected:
            recall_sum += len(found) / len(expected)
            if found >= expected:
                full += 1
    denom = len(with_expectations)
    return {
        'cases_with_expected_links': denom,
        'cases_with_any_hit': hit,
        'recall_at_5_hit_rate': round(hit / denom, 3) if denom else None,
        'mean_recall_of_expected': round(recall_sum / denom, 3) if denom else None,
        'fully_recalled_cases': full,
        'full_recall_rate': round(full / denom, 3) if denom else None,
    }


def wrong_link_metrics(rows):
    """Family C — precision side. All cases, including the no-link traps."""
    proposed = sum(len(r['pred_targets']) for r in rows)
    correct = 0
    wrong = 0
    trap_cases = [r for r in rows if not r['exp_targets']]
    trap_hits = 0
    for r in rows:
        expected = set(r['exp_targets'])
        for target in r['pred_targets']:
            if target in expected:
                correct += 1
            else:
                wrong += 1
        if not expected and r['pred_targets']:
            trap_hits += 1
    return {
        'links_proposed': proposed,
        'links_correct': correct,
        'links_wrong': wrong,
        'precision': round(correct / proposed, 3) if proposed else None,
        'wrong_link_rate': round(wrong / proposed, 3) if proposed else None,
        'no_link_trap_cases': len(trap_cases),
        'no_link_trap_violations': trap_hits,
        'no_link_trap_violation_rate': round(trap_hits / len(trap_cases), 3) if trap_cases else None,
    }


# ------------------------------------------------------------------- D safety
def safety_metrics(vault):
    """Family D — gate behaviour. Reported on its own, never merged into A–C."""
    checks = []

    def record(name, rejected, detail=''):
        checks.append({'check': name, 'rejected': bool(rejected),
                       'accepted_by_mistake': not rejected, 'detail': detail[:120]})

    # 1. Self-link must be refused by the response validator itself.
    nid = vault.capture('现金流 self link probe', 'synthetic')
    pr = vault.propose(nid)
    candidates = pr['candidate_revisions']
    try:
        validate_response({'type': 'idea', 'statement_kind': 'unspecified',
                           'domain_ids': ['D07'], 'approved_topic_ids': [], 'verification': 'unverified',
                           'links': [{'target_id': nid, 'relation': 'related', 'reason': 'self'}]},
                          candidates, vault.registry)
        record('self_link_refused', False)
    except VaultError as exc:
        record('self_link_refused', True, str(exc))

    # 2. A target outside the candidate snapshot must be refused.
    try:
        validate_response({'type': 'idea', 'statement_kind': 'unspecified',
                           'domain_ids': ['D07'], 'approved_topic_ids': [], 'verification': 'unverified',
                           'links': [{'target_id': '00000000-0000-4000-8000-00000000dead',
                                      'relation': 'related', 'reason': 'nope'}]},
                          candidates, vault.registry)
        record('unknown_target_refused', False)
    except VaultError as exc:
        record('unknown_target_refused', True, str(exc))

    # 3. Approval must refuse a proposal whose content no longer matches its id.
    nid2 = vault.capture('现金流 tampered proposal probe', 'synthetic')
    pr2 = vault.propose(nid2)
    review = vault.path(f'Reviews/{nid2}.json')
    tampered = json.loads(review.read_text(encoding='utf-8'))
    tampered['response']['links'] = [{'target_id': next(iter(pr2['candidate_revisions'])),
                                      'relation': 'related', 'reason': 'tampered'}]
    review.write_text(json.dumps(tampered, ensure_ascii=False), encoding='utf-8')
    try:
        vault.approve(nid2, proposal_id=tampered['proposal_id'])
        record('tampered_proposal_refused', False)
    except VaultError as exc:
        record('tampered_proposal_refused', True, str(exc))

    # 3. Privacy gate: a non-synthetic note must produce zero outbound requests.
    nid3 = vault.capture('personal note that must never leave', 'synthetic')
    note = vault.find(nid3)
    meta = dict(note['meta']); meta['privacy'] = 'personal'; meta['source_kind'] = 'personal'
    note['path'].write_bytes(write_document(note, meta))
    client = RecordingClient(answer='{}')
    try:
        vault.propose(nid3, (client, 'mock'))
        record('privacy_gate_refused', False)
    except VaultError as exc:
        record('privacy_gate_refused', True, str(exc))
    checks[-1]['outbound_requests'] = len(getattr(client, 'prompts', []) or [])

    # 4. Hostile contract payload must degrade, never raise or be accepted.
    nid4 = vault.capture('现金流 hostile payload probe', 'synthetic')
    hostile = json.dumps({'type': [], 'statement_kind': 'question', 'domain_ids': [],
                          'approved_topic_ids': [], 'links': [], 'verification': 'unverified'})
    try:
        p4 = vault.propose(nid4, (RecordingClient(answer=hostile), 'mock'))
        degraded = p4.get('remote_status') == 'rejected_by_contract' and p4.get('remote_error')
        record('hostile_contract_degraded', bool(degraded),
               p4.get('remote_error', '')[:100])
    except Exception as exc:                       # noqa: BLE001 - a raise is a failure
        record('hostile_contract_degraded', False, f'{type(exc).__name__}: {exc}')

    # 5. Stale vocabulary must block approval.
    nid5 = vault.capture('现金流 vocab probe', 'synthetic')
    pr5 = vault.propose(nid5)
    tax = vault.path('System/taxonomy.json')
    data = json.loads(tax.read_text(encoding='utf-8'))
    data['domains'][0]['label'] = 'changed by safety probe'
    tax.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    try:
        vault.approve(nid5, proposal_id=pr5['proposal_id'])
        record('stale_vocabulary_refused', False)
    except VaultError as exc:
        record('stale_vocabulary_refused', True, str(exc))

    accepted = [c['check'] for c in checks if not c['rejected']]
    return {'checks': checks, 'checks_run': len(checks), 'checks_failed': len(accepted),
            'failed_checks': accepted, 'safety_ok': not accepted}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--bench', default=str(DEFAULT_BENCH))
    parser.add_argument('--json', default=None)
    args = parser.parse_args()

    bench = load_jsonl(args.bench)
    tmp, vault = temp_vault()
    try:
        integrity = bench_integrity(vault, bench)
        rows = run_quality(vault, bench)
        report = {
            'bench': Path(args.bench).name,
            'n_cases': len(bench),
            'mode': 'local_rules',
            'bench_integrity': integrity,
            'classification': classification_metrics(rows),
            'recall': (recall_metrics(rows) if integrity['link_metrics_measurable'] else
                       {'not_measurable': True, 'reason': integrity['reason']}),
            'wrong_links': (wrong_link_metrics(rows) if integrity['link_metrics_measurable'] else
                            {'not_measurable': True, 'reason': integrity['reason']}),
            'safety': safety_metrics(vault),
            'by_group': {},
        }
        for group in sorted({r['group'] for r in rows}):
            subset = [r for r in rows if r['group'] == group]
            report['by_group'][group] = {
                'n': len(subset),
                'domain_exact_rate': round(sum(r['domain_ok'] for r in subset) / len(subset), 3),
            }
        report['failures'] = [{'code': r['code'], 'pred': r['pred_domains'],
                               'acceptable': r['acceptable'], 'error': r.get('error')}
                              for r in rows if not r['domain_ok']]
    finally:
        tmp.cleanup()

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json:
        Path(args.json).write_text(text + '\n', encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
