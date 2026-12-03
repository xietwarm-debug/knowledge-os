"""Windows 桌面一键入口：优先打开已初始化的独立个人知识库，否则打开演示库。"""
from __future__ import annotations

import sys
from pathlib import Path
from tkinter import Tk, messagebox

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.vault_core import VaultError  # noqa: E402
from tools import init_vault  # noqa: E402


def main():
    personal = init_vault.DEFAULT_PERSONAL_VAULT
    demo = ROOT / 'Knowledge-OS-Lab'
    target = personal if (personal / 'System' / 'VAULT_MANIFEST.json').is_file() else demo

    ui = Tk()
    ui.withdraw()
    try:
        res = init_vault.open_in_obsidian(target)
        if res.get('opened') == 'choose_vault':
            ui.clipboard_clear()
            ui.clipboard_append(str(target))
            ui.update()
            messagebox.showinfo(
                '打开知识工作台',
                '请在 Obsidian 选择“打开本地仓库”，将以下路径粘贴到文件夹栏：\n\n'
                + str(target)
                + '\n\n进入后将自动打开中文首页。下次双击这里即可一键直达。',
            )
    except (VaultError, OSError, ValueError, KeyError) as error:
        messagebox.showerror(
            '打开知识工作台',
            '请确认已安装 Obsidian，或先双击「初始化个人知识库.pyw」完成初始化。\n\n' + str(error),
        )
    finally:
        ui.destroy()


if __name__ == '__main__':
    main()
