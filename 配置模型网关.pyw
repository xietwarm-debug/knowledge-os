"""Windows local credential entry for the existing gateway."""
from tkinter import Tk, StringVar, ttk
from tools.gateway import GatewayError, save_key


def main():
    root = Tk()
    root.title('Knowledge OS · 本地模型网关')
    root.resizable(False, False)
    panel = ttk.Frame(root, padding=18)
    panel.grid()
    ttk.Label(panel, text='粘贴轮换后的反代 API 密钥').grid(sticky='w')
    ttk.Label(panel, text='仅保存到此工程已被 Git 忽略的本地密钥文件。').grid(sticky='w', pady=(3, 10))
    entry = ttk.Entry(panel, show='●', width=52)
    entry.grid(sticky='ew')
    status = StringVar()
    ttk.Label(panel, textvariable=status).grid(sticky='w', pady=5)

    def submit(*_):
        try:
            save_key(entry.get().strip())
        except (OSError, GatewayError) as exc:
            text = str(exc)
            if 'Existing key file' in text or isinstance(exc, FileExistsError):
                status.set('本地已有密钥，已保留原配置。')
            elif isinstance(exc, GatewayError):
                status.set('请输入有效的 API 密钥。')
            else:
                status.set('无法创建本地密钥文件，请检查工程目录权限。')
            return
        entry.delete(0, 'end')
        entry.configure(state='disabled')
        button.configure(state='disabled')
        status.set('已保存。可返回 Codex。')
        root.after(1200, root.destroy)

    button = ttk.Button(panel, text='保存到本机', command=submit)
    button.grid(sticky='e')
    root.bind('<Return>', submit)
    root.after(100, entry.focus_force)
    root.mainloop()


if __name__ == '__main__':
    main()
