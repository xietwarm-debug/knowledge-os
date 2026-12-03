"""Knowledge OS V0.2 桌面初始化、启动与安全备份中心（Windows 双击可用）。"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from tkinter import Tk, StringVar, filedialog, messagebox, ttk
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.vault_core import VaultError  # noqa: E402
from tools import backup as backup_tool  # noqa: E402
from tools import init_vault  # noqa: E402


def _open_vault_with_hint(root_ui: Tk, vault_path: Path):
    res = init_vault.open_in_obsidian(vault_path)
    if res.get('opened') == 'choose_vault':
        root_ui.clipboard_clear()
        root_ui.clipboard_append(str(vault_path))
        root_ui.update()
        messagebox.showinfo(
            '首次在 Obsidian 中打开',
            '已为您打开 Obsidian 仓库选择窗口，并将知识库路径复制到剪贴板：\n\n'
            f'{vault_path}\n\n'
            '操作步骤：\n'
            '1. 点击「打开本地仓库」，粘贴上方路径；\n'
            '2. 信任并启用随库自带的「知识工作台」插件；\n'
            '3. 之后双击「打开知识工作台」即可一键直达中文首页。',
        )


def main():
    env = init_vault.detect_environment()
    win = Tk()
    win.title('Knowledge OS V0.2 · 个人知识库初始化与启动中心')
    win.geometry('620x470')
    win.resizable(False, False)

    frame = ttk.Frame(win, padding=20)
    frame.pack(fill='both', expand=True)

    ttk.Label(frame, text='Knowledge OS V0.2', font=('Microsoft YaHei UI', 16, 'bold')).pack(anchor='w')
    ttk.Label(frame, text='独立个人知识操作系统 · 离线可用 · 原文零修改 · 隐私不出本机').pack(anchor='w', pady=(2, 12))

    # Environment status card
    env_box = ttk.LabelFrame(frame, text='运行环境自动检测', padding=12)
    env_box.pack(fill='x', pady=(0, 12))
    py_text = f"Python：已就绪（{env['python_version']}）" if env['python_path'] else 'Python：未检测到 3.10+'
    obs_text = f"Obsidian：已检测到（{env['obsidian_path']}）" if env['obsidian_found'] else 'Obsidian：未自动找到，请确认已安装桌面客户端'
    eng_text = f"引擎目录：{env['engine_root']}"
    ai_text = 'AI 状态：未配置模型时，全部记录、世界地图、搜索、图书馆与手动整理功能均完全可用'
    for line in (py_text, obs_text, eng_text, ai_text):
        ttk.Label(env_box, text=line, wraplength=550).pack(anchor='w', pady=2)

    # Personal vault path selector
    path_box = ttk.LabelFrame(frame, text='独立个人知识库位置（与 Git 演示库完全隔离）', padding=12)
    path_box.pack(fill='x', pady=(0, 12))
    path_var = StringVar(value=env['personal_vault_default'])
    row = ttk.Frame(path_box)
    row.pack(fill='x')
    ttk.Entry(row, textvariable=path_var, width=54).pack(side='left', fill='x', expand=True, padx=(0, 8))

    def choose_dir():
        chosen = filedialog.askdirectory(title='选择存放个人知识库的空文件夹')
        if chosen:
            path_var.set(str(Path(chosen) / 'Knowledge-OS-Personal'))

    ttk.Button(row, text='更改位置', command=choose_dir).pack(side='right')
    status_var = StringVar(value='提示：默认保存在工程内被 Git 忽略的 local-vault 目录，绝不修改你已有的其他 Obsidian 库。')
    ttk.Label(path_box, textvariable=status_var, wraplength=550).pack(anchor='w', pady=(6, 0))

    # Action buttons
    btn_row1 = ttk.Frame(frame)
    btn_row1.pack(fill='x', pady=(4, 8))

    def do_init_and_open():
        target = Path(path_var.get().strip())
        try:
            if (target / 'System' / 'VAULT_MANIFEST.json').is_file():
                status_var.set('检测到该个人知识库已初始化，正在直接打开首页…')
            else:
                res = init_vault.init_personal_vault(target)
                status_var.set(f"初始化完成：{res['domains']} 大领域、{res['topics']} 个基础导航主题已就绪。")
            _open_vault_with_hint(win, target)
        except (VaultError, OSError) as exc:
            messagebox.showerror('初始化失败', str(exc))

    def do_open_demo():
        demo = Path(env['demo_vault_path'])
        try:
            _open_vault_with_hint(win, demo)
        except (VaultError, OSError) as exc:
            messagebox.showerror('无法打开演示库', str(exc))

    def do_backup():
        target = Path(path_var.get().strip())
        vault = target if (target / 'System' / 'VAULT_MANIFEST.json').is_file() else Path(env['demo_vault_path'])
        try:
            res = backup_tool.create_backup(vault)
            messagebox.showinfo(
                '本地备份完成',
                f"已备份知识库：{res['vault_name']}\n"
                f"文件数量：{res['file_count']} 个（全部写入 SHA-256 校验清单）\n"
                f"备份文件：{res['archive_path']}",
            )
        except (VaultError, OSError) as exc:
            messagebox.showerror('备份失败', str(exc))

    def do_restore():
        archive = filedialog.askopenfilename(
            title='选择 Knowledge OS 备份压缩包',
            initialdir=str(ROOT / 'backups') if (ROOT / 'backups').is_dir() else str(ROOT),
            filetypes=[('ZIP 备份包', '*.zip')],
        )
        if not archive:
            return
        dest = filedialog.askdirectory(title='选择用于隔离恢复的空文件夹')
        if not dest:
            return
        restore_dir = Path(dest) / (Path(archive).stem + '-restored')
        try:
            res = backup_tool.restore_backup(archive, restore_dir)
            messagebox.showinfo(
                '隔离恢复与校验通过',
                f"已恢复到隔离目录：{res['restored_to']}\n"
                f"校验通过文件：{res['verified_files']} / {res['expected_files']}（SHA-256 全部一致）",
            )
        except (VaultError, OSError) as exc:
            messagebox.showerror('恢复失败', str(exc))

    ttk.Button(btn_row1, text='一键初始化并打开个人知识库', command=do_init_and_open).pack(side='left', padx=(0, 8))
    ttk.Button(btn_row1, text='打开合成演示库', command=do_open_demo).pack(side='left', padx=(0, 8))

    btn_row2 = ttk.Frame(frame)
    btn_row2.pack(fill='x', pady=(0, 8))
    ttk.Button(btn_row2, text='创建本地安全备份', command=do_backup).pack(side='left', padx=(0, 8))
    ttk.Button(btn_row2, text='隔离恢复并校验备份', command=do_restore).pack(side='left', padx=(0, 8))

    win.mainloop()


if __name__ == '__main__':
    main()
