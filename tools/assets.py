"""Operate the synthetic asset registry. Run with python -m tools.assets."""
import argparse
import json

from services.asset_registry import AssetRegistry
from services.vault_core import VaultError


def main():
    parser = argparse.ArgumentParser(description='实验库资产登记')
    parser.add_argument('--vault', required=True, help='工程 sandbox 下的合成实验库')
    sub = parser.add_subparsers(dest='command', required=True)
    commands = {'bind-root': ('bind_root', ['root_id', 'subfolder']),
                'create-work': ('create_work', ['title', 'creator', 'kind']),
                'register': ('register', ['work_id', 'root_id', 'relative_path', 'edition']),
                'verify': ('verify', ['asset_id']),
                'create-source': ('create_source', ['asset_id', 'filename'])}
    for cmd, (_, args) in commands.items():
        child = sub.add_parser(cmd)
        for arg in args:
            child.add_argument(arg)
    args = parser.parse_args()
    method, fields = commands[args.command]
    try:
        result = getattr(AssetRegistry(args.vault), method)(*(getattr(args, f) for f in fields))
    except (VaultError, OSError, ValueError) as exc:
        parser.exit(1, str(exc) + '\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
