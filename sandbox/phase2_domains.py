"""Run the domain benchmark through the production gateway and privacy gate."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sandbox.holdout_eval import evaluate, metrics, tempfile_vault
from services.remote_gate import CONTRACT
from tools.gateway import Client, config, model_id, secret


def run(split, api_key):
    source = ROOT / 'sandbox' / 'fixtures' / f'phase2_domain_{split}.tsv'
    cases = []
    for i, line in enumerate(source.read_text(encoding='utf-8-sig').splitlines(), 1):
        gold, record = line.split('\t', 1)
        cases.append({'id': f'{split}-{i:02}', 'record': record,
                      'acceptable_domains': [[] if gold == '-' else gold.split(',')]})
    cfg = config()
    model = model_id(cfg, 'deepseek-flash')
    workers = min(cfg['max_parallel'], 4)

    def batch(items):
        with tempfile_vault() as vault:
            return evaluate(vault, items, (Client(cfg, api_key), model))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = sorted((r for chunk in pool.map(batch, [cases[i::workers] for i in range(workers)])
                       for r in chunk), key=lambda r: r['id'])
    report = {'model': model, 'fixture_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
              'contract_sha256': hashlib.sha256(CONTRACT.encode()).hexdigest(),
              'metrics': metrics(rows, cases), 'status': dict(Counter(r.get('remote_status', 'error') for r in rows)),
              'rows': rows}
    out = ROOT / 'sandbox' / f'phase2_domain_{split}_results.json'
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(split, report['metrics'], report['status'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--send', action='store_true', required=True)
    parser.add_argument('split', choices=['dev', 'blind'])
    run(parser.parse_args().split, secret())
