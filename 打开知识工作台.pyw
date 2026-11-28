"""Windows 桌面入口。只定位随工程交付的独立实验库。"""
import json
import os
from pathlib import Path
from tkinter import Tk, messagebox
from urllib.parse import urlencode

root = Path(__file__).resolve().parent
vault = root / 'Knowledge-OS-Lab'
ui = Tk()
ui.withdraw()
try:
    if not (vault / '首页.md').is_file():
        raise OSError('请把启动文件与完整工程放在一起。')
    settings = Path(os.environ['APPDATA']) / 'obsidian' / 'obsidian.json'
    entries = json.loads(settings.read_text(encoding='utf8')).get('vaults', {}) if settings.exists() else {}
    known = any(Path(entry.get('path', '')) == vault for entry in entries.values())
    if known:
        os.startfile('obsidian://open?' + urlencode({'path': str(vault / '首页.md')}))
    else:
        ui.clipboard_clear()
        ui.clipboard_append(str(vault))
        ui.update()
        os.startfile('obsidian://choose-vault')
        messagebox.showinfo('打开知识工作台', '请在 Obsidian 选择“打开本地仓库”，将以下路径粘贴到文件夹栏：\n\n' + str(vault) + '\n\n进入后点“首页”。下次双击这里即可直达。')
except (OSError, ValueError, KeyError) as error:
    messagebox.showerror('打开知识工作台', '请确认已安装 Obsidian，并用它打开工程中的 Knowledge-OS-Lab 文件夹。\n\n' + str(error))
finally:
    ui.destroy()
