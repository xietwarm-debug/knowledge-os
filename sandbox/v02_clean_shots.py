"""Clean Obsidian 1.15.1 screenshot pass for Light theme and modal-free views."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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
    raise RuntimeError('Obsidian CLI not ready')


def shot(filename, wait_sec=1.5):
    time.sleep(wait_sec)
    target = SHOTS_DIR / filename
    rc, out, err = cli('dev:screenshot', f'path={target}', timeout=25)
    return {'file': filename, 'ok': target.is_file() and target.stat().st_size > 5000,
            'bytes': target.stat().st_size if target.is_file() else 0}


def close_all_modals():
    cli('eval', 'code=for (const b of document.querySelectorAll(".modal-close-button")) b.click(); "closed"')
    time.sleep(0.5)


def main():
    proc = subprocess.Popen([str(OBSIDIAN_EXE)])
    out_log = []
    try:
        wait_ready(30)
        time.sleep(2.5)
        close_all_modals()
        cli('eval', 'code=app.workspace.rightSplit && app.workspace.rightSplit.collapse(); "ok"')
        time.sleep(0.5)

        # Light theme Home (Obsidian API: app.changeTheme / setConfig theme=moonstone)
        cli('open', 'path=首页.md')
        time.sleep(2.0)
        cli('eval', 'code=app.vault.setConfig("theme", "moonstone"); app.updateTheme(); "light"')
        out_log.append(shot('02-首页-浅色.png', 1.5))

        # Back to Dark theme
        cli('eval', 'code=app.vault.setConfig("theme", "obsidian"); app.updateTheme(); "dark"')
        time.sleep(0.8)

        # Clean Note Detail with reader.js top ribbon
        cli('open', 'path=Notes/现金流.md')
        out_log.append(shot('09-笔记详情与双链.png', 2.0))

        # Clean Private Library shelf
        cli('open', 'path=Dashboards/私人图书馆.md')
        out_log.append(shot('10-私人图书馆.png', 2.2))

        # Clean Research Workbench
        cli('open', 'path=Dashboards/个人研究院.md')
        out_log.append(shot('12-个人研究院.png', 2.0))

        # Clean Review Center sidebar on Idea Universe
        cli('open', 'path=Dashboards/灵感宇宙.md')
        time.sleep(1.5)
        cli('command', 'id=knowledge-os:kos-review')
        out_log.append(shot('08-审核中心.png', 3.0))
        cli('eval', 'code=app.workspace.rightSplit && app.workspace.rightSplit.collapse(); "ok"')
        time.sleep(0.5)

        # Clean System Settings + Backup Modal
        cli('open', 'path=Dashboards/系统设置.md')
        time.sleep(1.8)
        cli('eval', 'code=const p = app.plugins.plugins["knowledge-os"]; new p.ui.BackupModal(app, p).open(); "ok"')
        out_log.append(shot('13-系统设置与备份.png', 1.4))
        close_all_modals()

        # Return to Home cleanly
        cli('open', 'path=首页.md')
        time.sleep(0.8)
    finally:
        subprocess.run(['taskkill', '/F', '/IM', 'Obsidian.exe'], capture_output=True)
        try:
            proc.wait(timeout=5)
        except Exception:
            pass
    print(json.dumps(out_log, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
