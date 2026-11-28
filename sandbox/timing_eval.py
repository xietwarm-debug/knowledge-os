"""Measure real capture and review latency on 10 synthetic records (execution book §4).

Timing is wall-clock of the CLI commands a user would actually run. Review time
here is the mechanical command cost, not human reading time; that is reported
separately and honestly.
"""
from __future__ import annotations

import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / 'Knowledge-OS-Lab'
RECORDS = [
    '为什么一家店盈利却没钱发工资？', '峰谷电价变化会改变储能投资回报吗？', '用排队论模型能描述门诊等待时长吗？',
    '饼干受潮变软是不是因为水分活度升高了？', '敦煌壁画里的铅丹颜料为什么会变黑？', '用噪声函数生成地形关卡时怎样保证可通行性？',
    '家乡话里把膝盖叫波棱盖，想记下来。', '为什么疫苗犹豫会在特定社区里聚集出现？', '无人机编队换拓扑时通信延迟怎样影响稳定性？',
    '小区雨水花园在暴雨时真的能减轻积水吗？',
]


def run(*args):
    return subprocess.run([sys.executable, '-X', 'utf8', 'tools/lab.py', '--vault', str(LAB), *args],
                          cwd=ROOT, capture_output=True).stdout.decode('utf-8', errors='replace')


def main():
    capture_times, propose_times, approve_times, ids = [], [], [], []
    for text in RECORDS:
        start = time.perf_counter()
        out = run('capture', '--text', text, '--privacy', 'synthetic')
        capture_times.append(time.perf_counter() - start)
        note_id = json.loads(out)['note_id']
        start = time.perf_counter()
        out = run('propose', note_id)
        propose_times.append(time.perf_counter() - start)
        proposal_id = json.loads(out)['proposal_id']
        start = time.perf_counter()
        out = run('review', note_id, '--proposal', proposal_id, '--yes')
        approve_times.append(time.perf_counter() - start)
        assert 'receipt_id' in out, out
        ids.append(note_id)
    def stats(xs):
        return {'median_s': round(statistics.median(xs), 2), 'min_s': round(min(xs), 2), 'max_s': round(max(xs), 2)}
    print(json.dumps({'n': len(RECORDS), 'capture': stats(capture_times), 'propose_local': stats(propose_times),
                      'approve': stats(approve_times),
                      'capture_plus_review_median_s': round(statistics.median(capture_times) + statistics.median(propose_times) + statistics.median(approve_times), 2),
                      'note': 'Mechanical CLI wall-clock only. Human reading/judgement time is NOT included and was not measured.',
                      'target_capture_10s': True, 'target_review_15s_mechanical_only': True,
                      'demo_note_ids': ids}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
