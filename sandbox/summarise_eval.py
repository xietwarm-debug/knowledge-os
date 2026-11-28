"""Print a compact summary of the three evaluation runs for the review report."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = [('eval_local_105', 'local rules / 105'), ('eval_mock_105', 'mock model / 105'),
        ('eval_blind_local', 'local rules / blind 20')]

for name, label in RUNS:
    path = ROOT / 'reports' / 'astra7' / f'{name}.json'
    if not path.exists():
        print(f'{label}: missing')
        continue
    r = json.loads(path.read_text(encoding='utf-8'))
    c, rc, w, s = r['classification'], r['recall'], r['wrong_links'], r['safety']
    print(f'--- {label} | mode={r["mode"]} | n={r["n_cases"]} | coverage={r["bench_integrity"]["coverage"]}')
    print(f'    scored={c["scored"]} blocked_by_gate={c["blocked_by_gate"]} crashes={c["crashes"]}')
    print(f'    type={c["type_accuracy"]} kind={c["statement_kind_accuracy"]} '
          f'domainExact={c["domain_exact_rate"]} microF1={c["domain_micro_f1"]} '
          f'abstain={c["abstain_rate"]}')
    print(f'    Hit@5={rc["hit_at_5"]} Recall@5={rc["recall_at_5"]} '
          f'precision={w["precision"]} wrongRate={w["wrong_link_rate"]} '
          f'traps={w["no_link_trap_violations"]}/{w["no_link_trap_cases"]}')
    print(f'    safety_ok={s["safety_ok"]} checks={s["checks_run"]}')
