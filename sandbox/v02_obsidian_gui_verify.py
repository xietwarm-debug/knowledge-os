"""Real Obsidian 1.15.1 desktop GUI acceptance and screenshot capture for Knowledge OS V0.2.

Targets ONLY `vault=Knowledge-OS-Lab` (never touches any formal user vault).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.init_vault import write_plugin_runtime_config  # noqa: E402

OBSIDIAN_EXE = Path(r'D:\app\obsidian\Obsidian.exe')
OBSIDIAN_CLI = Path(r'D:\app\obsidian\Obsidian.com')
VAULT_NAME = 'Knowledge-OS-Lab'
SHOTS_DIR = ROOT / 'docs' / 'screenshots' / 'v0.2'


def cli(*args, timeout=25):
    cmd = [str(OBSIDIAN_CLI), f'vault={VAULT_NAME}', *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', timeout=timeout)
    return proc.returncode, (proc.stdout or '').strip(), (proc.stderr or '').strip()


def wait_ready(max_wait=25):
    deadline = time.time() + max_wait
    while time.time() < deadline:
        rc, out, _ = cli('version', timeout=8)
        if rc == 0 and out:
            return out
        time.sleep(1.0)
    raise RuntimeError('Obsidian CLI did not become ready in time.')


def eval_js(code):
    wrapped = f'(async () => {{ {code} }})()'
    rc, out, err = cli('eval', f'code={wrapped}', timeout=25)
    return rc, out, err


def shot(filename, wait_sec=1.6):
    time.sleep(wait_sec)
    target = SHOTS_DIR / filename
    rc, out, err = cli('dev:screenshot', f'path={target}', timeout=25)
    ok = target.is_file() and target.stat().st_size > 5000
    return {'file': filename, 'ok': ok, 'bytes': target.stat().st_size if target.is_file() else 0, 'rc': rc, 'err': err[:120]}


def close_modals():
    eval_js('document.querySelectorAll(".modal-close-button").forEach(b => b.click()); return "closed";')
    time.sleep(0.6)


def main():
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    # Ensure git-ignored runtime data.json points to our working Python executable
    write_plugin_runtime_config(ROOT / VAULT_NAME, python_path=sys.executable, engine_root=ROOT, default_privacy='private')

    proc = subprocess.Popen([str(OBSIDIAN_EXE)])
    results = {'screenshots': [], 'checks': {}}
    try:
        version = wait_ready(30)
        results['obsidian_version'] = version
        time.sleep(2.5)

        # Attach debugger so dev:errors captures any runtime issues
        cli('dev:debug', 'on')
        cli('dev:errors', 'clear')
        eval_js('await app.plugins.disablePlugin("knowledge-os"); await app.plugins.enablePlugin("knowledge-os"); return "reloaded";')
        time.sleep(2.5)
        close_modals()
        eval_js('app.workspace.rightSplit?.collapse(); return "collapsed";')

        # Dark theme Home
        cli('command', 'id=theme:use-dark')
        cli('open', 'path=首页.md')
        time.sleep(3.0)
        rc_kpi, kpi_text, _ = cli('dev:dom', 'selector=.kos-kpi-grid', 'text')
        results['checks']['home_kpi_rendered'] = bool(kpi_text and '知识记录' in kpi_text)
        results['screenshots'].append(shot('01-首页-深色.png', 1.2))

        # Light theme Home
        cli('command', 'id=theme:use-light')
        results['screenshots'].append(shot('02-首页-浅色.png', 1.5))

        # Switch back to Dark for consistent high-contrast shots
        cli('command', 'id=theme:use-dark')
        time.sleep(1.0)

        # World Map with 5-facet topic explorer
        cli('open', 'path=World/世界地图.md')
        time.sleep(2.5)
        _, wm_cnt, _ = cli('dev:dom', 'selector=.kos-topic-card', 'total')
        results['checks']['world_map_topic_cards'] = wm_cnt
        results['screenshots'].append(shot('03-世界地图.png', 1.2))

        # Single Domain page with 5-facet tabs + Bases
        cli('open', 'path=World/经济、金融与商业.md')
        time.sleep(2.5)
        _, dom_tabs, _ = cli('dev:dom', 'selector=.kos-tab', 'total')
        results['checks']['domain_facet_tabs'] = dom_tabs
        results['screenshots'].append(shot('04-领域五维主题.png', 1.2))

        # Open Topic Detail Modal for T-0006 (现金流)
        eval_js('const p = app.plugins.plugins["knowledge-os"]; new p.ui.TopicDetailModal(app, p, "T-0006").open(); return "ok";')
        time.sleep(2.0)
        _, td_text, _ = cli('dev:dom', 'selector=.kos-topic-header', 'text')
        results['checks']['topic_detail_rendered'] = '现金流' in (td_text or '')
        results['screenshots'].append(shot('05-主题详情.png', 1.0))
        close_modals()

        # Idea Universe + Quick Capture Modal
        cli('open', 'path=Dashboards/灵感宇宙.md')
        time.sleep(2.2)
        results['screenshots'].append(shot('06-灵感宇宙.png', 1.0))
        cli('command', 'id=knowledge-os:kos-capture')
        time.sleep(1.2)
        results['screenshots'].append(shot('07-快速捕获灵感.png', 0.8))
        close_modals()

        # Review Center sidebar
        cli('command', 'id=knowledge-os:kos-review')
        time.sleep(3.5)
        _, rev_banner, _ = cli('dev:dom', 'selector=.kos-status-banner', 'text')
        results['checks']['review_status_banner'] = rev_banner
        results['screenshots'].append(shot('08-审核中心.png', 1.2))
        eval_js('app.workspace.rightSplit?.collapse(); return "collapsed";')
        time.sleep(0.5)

        # Note Detail with reader.js ribbon & badges
        cli('open', 'path=Notes/现金流.md')
        time.sleep(2.0)
        _, rdr_text, _ = cli('dev:dom', 'selector=.kos-reader', 'text')
        results['checks']['note_reader_ribbon'] = '编辑分类与主题' in (rdr_text or '')
        results['screenshots'].append(shot('09-笔记详情与双链.png', 1.0))

        # Private Library shelf
        cli('open', 'path=Dashboards/私人图书馆.md')
        time.sleep(2.5)
        _, lib_cnt, _ = cli('dev:dom', 'selector=.kos-lib-card', 'total')
        results['checks']['library_cards'] = lib_cnt
        results['screenshots'].append(shot('10-私人图书馆.png', 1.0))

        # Chinese Search Modal
        cli('command', 'id=knowledge-os:kos-search')
        time.sleep(1.0)
        eval_js('const i = document.querySelector(".kos-search-input"); if (i) { i.value = "现金流"; i.dispatchEvent(new Event("input")); } return "typed";')
        time.sleep(1.5)
        _, sr_cnt, _ = cli('dev:dom', 'selector=.kos-result', 'total')
        results['checks']['search_hits_rendered'] = sr_cnt
        results['screenshots'].append(shot('11-中文搜索.png', 0.8))
        close_modals()

        # Research Workbench
        cli('open', 'path=Dashboards/个人研究院.md')
        time.sleep(2.0)
        results['screenshots'].append(shot('12-个人研究院.png', 0.8))

        # System Settings & Backup Modal
        cli('open', 'path=Dashboards/系统设置.md')
        time.sleep(2.0)
        eval_js('const p = app.plugins.plugins["knowledge-os"]; new p.ui.BackupModal(app, p).open(); return "ok";')
        time.sleep(1.5)
        results['screenshots'].append(shot('13-系统设置与备份.png', 0.8))
        close_modals()

        # Collect any runtime JS errors
        _, errs, _ = cli('dev:errors')
        results['checks']['dev_errors'] = errs

        # Return to Home cleanly
        cli('open', 'path=首页.md')
        time.sleep(0.8)
    finally:
        # Close Obsidian cleanly
        subprocess.run(['taskkill', '/F', '/IM', 'Obsidian.exe'], capture_output=True)
        try:
            proc.wait(timeout=5)
        except Exception:
            pass

    out_path = ROOT / 'sandbox' / 'v02_gui_verify_results.local.json'
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
