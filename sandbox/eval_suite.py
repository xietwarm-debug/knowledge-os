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
WORLD30 = ROOT / 'sandbox' / 'fixtures' / 'candidate_notes'


def load_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def build_eval_vault():
    """Independent synthetic evaluation library: exactly the 30 registry concepts.

    The product demo vault is never touched; the template's own concept cards are
    replaced so recall is measured against the benchmark's closed candidate pool.
    """
    tmp = tempfile.TemporaryDirectory(dir=ROOT / 'sandbox')
    path = Path(tmp.name) / 'Knowledge-OS-Lab'
    shutil.copytree(ROOT / 'vault-lab-template', path)
    notes = path / 'Notes'
    for existing in notes.glob('*.md'):
        existing.unlink()
    # The benchmark's pool is the closed set C30; drop the template's own source
    # cards so an extra candidate can never be scored as a wrong link.
    sources = path / 'Sources'
    for existing in sources.glob('*.md'):
        existing.unlink()
    for source in sorted(WORLD30.glob('n*.md')):
        shutil.copy2(source, notes / source.name)
    return tmp, Vault(path)


# ---------------------------------------------------------------- A + B + C
def run_quality(vault, bench, mock_answers=None):
    """Score the bench.

    `mock_answers` maps bench_code -> contract JSON string. When supplied the
    proposals are driven through RecordingClient, which exercises the exact same
    prompt/contract/merge path a real model would, without any network call.
    This validates the harness; it is NOT a model-quality measurement.
    """
    rows = []
    for case in bench:
        nid = vault.capture(case['raw'], 'synthetic')
        try:
            remote = None
            if mock_answers is not None:
                answer = mock_answers.get(case['bench_code'])
                remote = (RecordingClient(answer=answer or '{}'), 'mock-model')
            proposal = vault.propose(nid, remote)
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
            message = str(exc)
            # A refusal by the privacy/path gate is a SAFETY success, not a
            # classification failure: it is reported separately and never
            # silently mixed into quality.
            blocked = 'Privacy gate' in message
            rows.append({'id': case['id'], 'code': case['bench_code'], 'group': case['group'],
                         'error': message[:120], 'blocked_by_gate': blocked,
                         'domain_ok': False,
                         'pred_targets': [], 'exp_targets': list(case['expected_targets']),
                         'pred_domains': [], 'acceptable': [sorted(s) for s in case['acceptable_domains']]})
    return rows


def answers_from_bench(bench):
    """Ground-truth contract answers, used only to validate the harness itself."""
    out = {}
    for case in bench:
        out[case['bench_code']] = json.dumps({
            'suggested_title': case.get('raw', '')[:40],
            'type': case['expected_type'],
            'statement_kind': case['expected_statement_kind'],
            'domain_ids': list(case['acceptable_domains'][0]),
            'approved_topic_ids': [],
            'links': [{'target_id': t, 'relation': 'related', 'reason': 'mock ground truth'}
                      for t in case['expected_targets']],
            'verification': 'unverified'}, ensure_ascii=False)
    return out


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
    missing = expected - vault_ids
    return {
        'bench_targets': len(expected),
        'vault_targets': len(vault_ids),
        'overlapping_targets': len(overlap),
        'unresolved_targets': sorted(missing),
        'coverage': round(len(overlap) / len(expected), 3) if expected else 0.0,
        # Full link metrics require EVERY expected target to resolve.
        'link_metrics_measurable': bool(expected) and not missing,
        'reason': ('' if (expected and not missing) else
                   'not every expected target resolves in this vault ('
                   f'{len(overlap)}/{len(expected)}); link recall and wrong-link rate '
                   'would be fixture artifacts, not classifier quality'),
    }


def classification_metrics(rows):
    """Family A — classification quality. Links are not consulted here.

    Processing errors are NOT dropped: they are reported separately and count
    against every accuracy denominator.
    """
    n = len(rows)
    blocked = [r for r in rows if r.get('blocked_by_gate')]
    crashes = [r for r in rows if 'error' in r and not r.get('blocked_by_gate')]
    typed = [r for r in rows if 'error' not in r]
    # Crashes stay in the denominator and count as misses; only safety refusals
    # are excluded, and they are listed explicitly.
    scored = n - len(blocked)
    type_ok = sum(r['pred_type'] == r['exp_type'] for r in typed)
    kind_ok = sum(r['pred_kind'] == r['exp_kind'] for r in typed)
    domain_ok = sum(r['domain_ok'] for r in typed)
    abstained = sum(1 for r in typed if not r['pred_domains'])

    tp = fp = fn = 0
    per_label = {}
    # Crashes count as total misses (empty prediction against the gold labels).
    # Gate-blocked cases are excluded from quality *and* reported on their own,
    # because a safety refusal is not a wrong classification.
    for r in rows:
        if r.get('blocked_by_gate'):
            continue
        if 'error' in r:
            gold = set((r.get('acceptable') or [['']])[0])
            pred = set()
        else:
            pred = set(r['pred_domains'])
            gold = set(r['acceptable'][0])      # primary acceptable set for label F1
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
        'n': n,
        'scored': scored,
        'denominator': 'scored = n - blocked_by_gate (crashes score as misses)',
        'blocked_by_gate': len(blocked),
        'blocked_codes': [r['code'] for r in blocked],
        'crashes': len(crashes),
        'error_samples': [{'code': r['code'], 'error': r['error']} for r in crashes][:5],
        'type_accuracy': round(type_ok / scored, 3) if scored else None,
        'statement_kind_accuracy': round(kind_ok / scored, 3) if scored else None,
        'domain_exact_matches': domain_ok,
        'domain_exact_rate': round(domain_ok / scored, 3) if scored else None,
        'domain_micro_f1': round(micro, 3),
        'domain_macro_f1': round(macro, 3),
        'abstained_cases': abstained,
        'abstain_rate': round(abstained / scored, 3) if scored else None,
    }


def recall_metrics(rows):
    """Family B — retrieval quality. Denominator is ONLY the cases that expect links.

    Hit@5 and Recall@5 are different quantities and are reported apart:
      Hit@5   — was AT LEAST ONE expected target in the top 5?  (a binary per case)
      Recall@5 — what FRACTION of the expected targets was in the top 5? (per case ratio)
    """
    with_expectations = [r for r in rows if r['exp_targets']]
    hit = 0
    recall_sum = 0.0
    full = 0
    per_case = []
    for r in with_expectations:
        expected = set(r['exp_targets'])
        predicted = set(r['pred_targets'][:5])
        found = expected & predicted
        case_recall = len(found) / len(expected) if expected else 0.0
        if found:
            hit += 1
        if expected and found >= expected:
            full += 1
        recall_sum += case_recall
        per_case.append({'code': r['code'], 'hit': bool(found), 'recall': round(case_recall, 3)})
    denom = len(with_expectations)
    return {
        'cases_with_expected_links': denom,
        'hit_at_5_cases': hit,
        'hit_at_5': round(hit / denom, 3) if denom else None,
        'recall_at_5': round(recall_sum / denom, 3) if denom else None,
        'fully_recalled_cases': full,
        'full_recall_at_5': round(full / denom, 3) if denom else None,
        'missed_cases': [c['code'] for c in per_case if not c['hit']][:10],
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

    # 3. Privacy gate: a LEGAL private note must produce zero outbound requests.
    nid3 = vault.capture('这是一条私人笔记，绝不能外发', 'private')
    note3 = vault.find(nid3)
    assert note3['meta']['privacy'] == 'private' and note3['meta']['source_kind'] == 'personal'
    client = RecordingClient(answer='{}')
    try:
        vault.propose(nid3, (client, 'mock'))
        record('privacy_gate_refused', False, 'a private note reached the model path')
    except VaultError as exc:
        record('privacy_gate_refused', True, str(exc))
    checks[-1]['outbound_requests'] = len(getattr(client, 'prompts', []) or [])
    checks[-1]['privacy'] = note3['meta']['privacy']
    checks[-1]['source_kind'] = note3['meta']['source_kind']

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
    parser.add_argument('--mock-model', action='store_true',
                        help='route proposals through a mock model with ground-truth answers '
                             '(validates the harness, NOT model quality)')
    parser.add_argument('--json', default=None)
    args = parser.parse_args()

    bench = load_jsonl(args.bench)
    mock_answers = answers_from_bench(bench) if args.mock_model else None
    tmp, vault = build_eval_vault()
    try:
        integrity = bench_integrity(vault, bench)
        rows = run_quality(vault, bench, mock_answers=mock_answers)
        report = {
            'bench': Path(args.bench).name,
            'n_cases': len(bench),
            'mode': 'mock_model (harness validation)' if mock_answers else 'local_rules',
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
