"""Install the bundled Knowledge OS plugin into a vault's .obsidian directory.

Only our own plugin is installed; no third-party code is fetched. Running this on
the template keeps new experiment and personal vaults ready to use.

    python tools/install_plugin.py --vault Knowledge-OS-Lab
    python tools/install_plugin.py --vault vault-lab-template
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'plugin' / 'knowledge-os'
PLUGIN_ID = 'knowledge-os'
PLUGIN_FILES = ('manifest.json', 'main.js', 'ui.js', 'reader.js', 'styles.css')


def install(vault_path):
    vault = Path(vault_path)
    if not vault.exists():
        raise SystemExit(f'vault not found: {vault}')
    obsidian = vault / '.obsidian'
    target = obsidian / 'plugins' / PLUGIN_ID
    target.mkdir(parents=True, exist_ok=True)
    for name in PLUGIN_FILES:
        shutil.copy2(SOURCE / name, target / name)
    enabled_path = obsidian / 'community-plugins.json'
    enabled = []
    if enabled_path.exists():
        try:
            enabled = json.loads(enabled_path.read_text(encoding='utf-8'))
        except ValueError:
            enabled = []
    if PLUGIN_ID not in enabled:
        enabled.append(PLUGIN_ID)
    enabled_path.write_text(json.dumps(enabled, ensure_ascii=False, indent=2) + '\n',
                            encoding='utf-8')
    return {'vault': str(vault), 'installed': str(target), 'enabled': enabled}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--vault', action='append', required=True)
    args = parser.parse_args()
    for vault in args.vault:
        print(json.dumps(install(vault), ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
