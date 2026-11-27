"""Report local tool availability without installing anything or reading private files."""
import json
import platform
import shutil
import subprocess
import sys


def version(tool):
    path = shutil.which(tool)
    if not path:
        return {'available': False}
    try:
        proc = subprocess.run([path, '--version'], capture_output=True, text=True, timeout=8)
        return {'available': True, 'version': (proc.stdout or proc.stderr).splitlines()[0][:160] if (proc.stdout or proc.stderr) else None, 'exit': proc.returncode}
    except (OSError, subprocess.TimeoutExpired):
        return {'available': True, 'version': None}

if __name__ == '__main__':
    print(json.dumps({'platform': platform.system(), 'python': sys.version.split()[0],
                      'python_compatible': sys.version_info >= (3, 10),
                      'git': version('git'), 'node': version('node'),
                      'obsidian_cli_found': bool(shutil.which('obsidian')),
                      'note': 'No vault scan, installation, GPU detection, network or credential reads.'}, indent=2))
