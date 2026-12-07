"""Instalador (wizard) do PETAI para Windows. So biblioteca padrao, sem direitos de administrador.

Duplo clique:        instala (assistente passo a passo)
setup.pyw --uninstall   desinstala (tambem aparece em "Aplicativos instalados")

Instalacao silenciosa (para TI / scripts):
  pythonw setup.pyw --silent [--dir CAMINHO] [--autostart|--no-autostart] [--no-startmenu] [--no-desktop]
                    [--mode bar|card] [--no-weather] [--widget] [--no-launch]
  pythonw setup.pyw --uninstall --silent [--purge]

O que ele faz (tudo no perfil do usuario, nada fora dele):
  * copia os arquivos para %LOCALAPPDATA%\\Programs\\ClaudePet
  * atalhos no Menu Iniciar (e opcionalmente na Area de Trabalho)
  * opcional: iniciar com o Windows (HKCU\\...\\Run)
  * registra a desinstalacao em HKCU\\...\\Uninstall\\ClaudePet
"""
import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))
import i18n  # noqa: E402
from i18n import t as tr  # noqa: E402

APP = "ClaudePet"   # id interno (pasta de instalacao, chaves do registro): nao muda para nao quebrar instalacoes existentes
NAME = "PETAI"      # nome que aparece para o usuario (atalhos, janelas, textos)
try:
    VERSION = (Path(__file__).resolve().parent / "VERSION").read_text(encoding="utf-8").strip() or "1.0.0"
except OSError:
    VERSION = "1.0.0"
PUBLISHER = "Math-benites"
FILES = ["claudepet.pyw", "claudebar.py", "tray.py", "updater.py", "i18n.py", "scenery.py", "coins.py", "minipill.py", "setup.pyw", "README.md", "LICENSE", "VERSION"]
DIRS = ["pet-assets", "locales"]
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\%s" % APP
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW

HERE = Path(__file__).resolve().parent
ORANGE, DARK = "#d97757", "#1f1d1b"

# mascote 16x16 para o icone e o banner
ART = [
    "................", "................", "....OOOOOOOO....", "....OOOOOOOO....", "....ODOOOODO....", "....ODOOOODO....",
    "..OOOOOOOOOOOO..", "..OOOOOOOOOOOO..", "....OOOOOOOO....", "....OOOOOOOO....", "....OOOOOOOO....",
    "....O.O..O.O....", "....O.O..O.O....", "................", "................", "................",
]


# ---------- utilidades ----------
def default_dir():
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Programs" / APP


def cfg_path():
    return Path(os.environ.get("APPDATA", Path.home())) / "ClaudeBar" / "claudepet.json"


def pythonw():
    exe = Path(sys.executable)
    if exe.name.lower() == "python.exe":
        cand = exe.with_name("pythonw.exe")
        if cand.exists():
            return cand
    return exe


def ps(command):
    """Roda um comando PowerShell sem janela; devolve a saida."""
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", command],
                       capture_output=True, text=True, creationflags=NO_WINDOW)
    return (r.stdout or "").strip()


def q(s):  # aspas simples do PowerShell
    return str(s).replace("'", "''")


def folder(name):
    return Path(ps("[Environment]::GetFolderPath('%s')" % name) or "")


def start_menu_dir():
    return Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / NAME


def make_ico(path):
    """Icone .ico (32x32, ARGB) do mascote, sem dependencias."""
    W = H = 32
    colors = {"O": (0xDD, 0x77, 0x5B), "D": (0x2A, 0x1F, 0x1B)}
    xor = bytearray()
    for y in range(H - 1, -1, -1):
        for x in range(W):
            ch = ART[y // 2][x // 2]
            if ch in colors:
                r, g, b = colors[ch]
                xor += bytes((b, g, r, 255))
            else:
                xor += bytes(4)
    mask = bytes(((W + 31) // 32 * 4) * H)
    bih = struct.pack("<IiiHHIIiiII", 40, W, H * 2, 1, 32, 0, len(xor) + len(mask), 0, 0, 0, 0)
    img = bih + bytes(xor) + mask
    path.write_bytes(struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", W, H, 0, 0, 1, 32, len(img), 22) + img)


def make_shortcut(lnk, target, args, workdir, icon, desc):
    lnk.parent.mkdir(parents=True, exist_ok=True)
    ps("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');$s.TargetPath='%s';$s.Arguments='%s';"
       "$s.WorkingDirectory='%s';$s.IconLocation='%s';$s.Description='%s';$s.Save()"
       % (q(lnk), q(target), q(args), q(workdir), q(icon), q(desc)))


def stop_running():
    """Fecha instancias em execucao do PETAI (necessario para atualizar/remover arquivos em uso)."""
    ps("Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' OR Name='python.exe'\" | "
       "Where-Object { $_.CommandLine -like '*claudepet.pyw*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")


# ---------- registro ----------
def reg_set_run(on, dest):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        for nm in ((APP,) if on else (APP, NAME)):  # APP e o nome antigo da entrada; NAME (PETAI) e o atual
            try:
                winreg.DeleteValue(k, nm)
            except OSError:
                pass
        if on:
            winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, '"%s" "%s"' % (pythonw(), dest / "claudepet.pyw"))


def reg_autostart():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            for nm in (NAME, APP):
                try:
                    winreg.QueryValueEx(k, nm)
                    return True
                except OSError:
                    pass
        return False
    except OSError:
        return False


def reg_write_uninstall(dest, size_kb):
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
        for name, val in (("DisplayName", NAME), ("DisplayVersion", VERSION), ("Publisher", PUBLISHER),
                          ("InstallLocation", str(dest)), ("DisplayIcon", str(dest / "claudepet.ico")),
                          ("UninstallString", '"%s" "%s" --uninstall' % (pythonw(), dest / "setup.pyw")),
                          ("QuietUninstallString", '"%s" "%s" --uninstall --silent' % (pythonw(), dest / "setup.pyw"))):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, int(size_kb))


def reg_remove_uninstall():
    import winreg
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass


def installed_dir():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
            return Path(winreg.QueryValueEx(k, "InstallLocation")[0])
    except OSError:
        return None


# ---------- instalar / desinstalar ----------
def check_source():
    missing = [f for f in FILES if f != "setup.pyw" and not (HERE / f).exists()] + [d for d in DIRS if not (HERE / d).is_dir()]
    if missing:
        raise RuntimeError("Program files not found next to the installer: " + ", ".join(missing))


def do_install(opts, log=print, step=lambda *_: None, pump=lambda: None, notify=None):
    check_source()
    dest = Path(opts["dir"]).expanduser()
    log(tr("s.log_closing", NAME))
    stop_running()
    step(10)
    log(tr("s.log_copy", dest))
    dest.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        if (HERE / f).resolve() != (dest / f).resolve():
            shutil.copy2(HERE / f, dest / f)
    for d in DIRS:
        if (HERE / d).resolve() != (dest / d).resolve():
            shutil.copytree(HERE / d, dest / d, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    make_ico(dest / "claudepet.ico")
    if opts.get("widget") and (HERE / "windows-widget").is_dir():
        if (HERE / "windows-widget").resolve() != (dest / "windows-widget").resolve():
            shutil.copytree(HERE / "windows-widget", dest / "windows-widget", dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__", "bin", "obj"))
    step(45)
    # configuracao inicial (nao sobrescreve posicao/ajustes de uma instalacao anterior)
    cp = cfg_path()
    cp.parent.mkdir(parents=True, exist_ok=True)
    cfg = {}
    try:
        cfg = json.loads(cp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    cfg.update({"mode": opts["mode"], "weather": bool(opts["weather"])})
    cfg.setdefault("fx", True)
    cp.write_text(json.dumps(cfg), encoding="utf-8")
    step(55)
    pw, script, ico = pythonw(), dest / "claudepet.pyw", dest / "claudepet.ico"
    if opts["startmenu"]:
        log(tr("s.log_sm"))
        sm = start_menu_dir()
        shutil.rmtree(sm.parent / APP, ignore_errors=True)  # pasta antiga 'ClaudePet' do Menu Iniciar
        make_shortcut(sm / (NAME + ".lnk"), pw, '"%s"' % script, dest, ico, tr("s.desc"))
        make_shortcut(sm / (tr("s.uninstall") + " %s.lnk" % NAME), pw, '"%s" --uninstall' % (dest / "setup.pyw"), dest, ico, tr("s.desc_un", NAME))
    step(70)
    if opts["desktop"]:
        log(tr("s.log_desk"))
        desk = folder("Desktop")
        if str(desk):
            try:
                (desk / (APP + ".lnk")).unlink()  # atalho antigo
            except OSError:
                pass
            make_shortcut(desk / (NAME + ".lnk"), pw, '"%s"' % script, dest, ico, tr("s.desc"))
    step(80)
    reg_set_run(bool(opts["autostart"]), dest)
    log(tr("s.log_auto", tr("s.on") if opts["autostart"] else tr("s.off")))
    size = sum(p.stat().st_size for p in dest.rglob("*") if p.is_file()) // 1024
    reg_write_uninstall(dest, size)
    log(tr("s.log_reg"))
    if opts.get("widget"):
        log(tr("s.log_widget"))
        if widget_supported() and not devmode_on():
            log(tr("s.devmode_msg"))
            if notify:
                notify(tr("s.devmode_msg"))  # avisa antes de abrir as Configuracoes
        if widget_supported() and run_widget_script(dest, [] if not opts.get("silent") else ["-NoWait"], log, pump):
            opts["widget_ok"] = True
            log(tr("s.log_widget_ok"))
        else:
            log(tr("s.log_widget_fail"))  # nao e fatal: o resto ja esta instalado
    step(100)
    return dest


def do_uninstall(purge=False, log=print):
    dest = installed_dir() or HERE
    log(tr("s.log_un_closing", NAME))
    stop_running()
    reg_set_run(False, dest)
    if (dest / "windows-widget" / "Install.ps1").exists():
        run_widget_script(dest, ["-Uninstall"], log)
    reg_remove_uninstall()
    shutil.rmtree(start_menu_dir(), ignore_errors=True)
    shutil.rmtree(start_menu_dir().parent / APP, ignore_errors=True)  # pasta antiga do Menu Iniciar
    try:
        desk = folder("Desktop")
        for nm in (NAME, APP):  # atalho atual e o antigo (ClaudePet)
            if str(desk) and (desk / (nm + ".lnk")).exists():
                (desk / (nm + ".lnk")).unlink()
    except OSError:
        pass
    if purge:
        shutil.rmtree(cfg_path().parent, ignore_errors=True)
    shutil.rmtree(dest, ignore_errors=True)
    if dest.exists():  # setup.pyw em uso: remove logo depois que este processo terminar
        subprocess.Popen(["cmd", "/c", "ping -n 3 127.0.0.1 >nul & rmdir /s /q \"%s\"" % dest], creationflags=NO_WINDOW)
    log(tr("s.log_un"))


def widget_supported():
    """Widget da tela de bloqueio: so Windows 11 (build 22000+) x64/arm64."""
    try:
        return sys.getwindowsversion().build >= 22000
    except AttributeError:
        return False


def devmode_on():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock") as k:
            return winreg.QueryValueEx(k, "AllowDevelopmentWithoutDevLicense")[0] == 1
    except OSError:
        return False


def run_widget_script(dest, args, log=print, pump=lambda: None):
    """Roda windows-widget/Install.ps1 (baixa .NET/Pillow se faltarem) mostrando a saida no log. True se deu certo."""
    import queue
    import threading
    script = Path(dest) / "windows-widget" / "Install.ps1"
    if not script.exists():
        return False
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)] + list(args)
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
                                text=True, encoding="utf-8", errors="replace")
    except OSError as ex:
        log(str(ex))
        return False
    q = queue.Queue()
    threading.Thread(target=lambda: [q.put(ln.rstrip()) for ln in proc.stdout] and q.put(None), daemon=True).start()
    while proc.poll() is None or not q.empty():
        pump()
        try:
            ln = q.get(timeout=0.05)
        except queue.Empty:
            continue
        if ln:
            log(ln[:110])
    return proc.returncode == 0


def launch(dest):
    subprocess.Popen([str(pythonw()), str(dest / "claudepet.pyw")], cwd=str(dest), creationflags=NO_WINDOW)


# ---------- assistente (GUI) ----------
class Wizard:
    def __init__(self, uninstall=False):
        self.uninstall = uninstall
        self.root = tk.Tk()
        r = self.root
        r.title("%s - %s" % (NAME, tr("s.title_uninstall") if uninstall else tr("s.title_install")))
        r.geometry("600x400")
        r.resizable(False, False)
        r.configure(bg="white")
        st = ttk.Style(r)
        for s in ("TCheckbutton", "TRadiobutton"):
            st.configure(s, background="white")
        self.dir = tk.StringVar(value=str(installed_dir() or default_dir()))
        self.v_start = tk.BooleanVar(value=True)
        self.v_desktop = tk.BooleanVar(value=True)
        self.v_auto = tk.BooleanVar(value=True)
        self.v_launch = tk.BooleanVar(value=True)
        self.v_weather = tk.BooleanVar(value=True)
        self.v_widget = tk.BooleanVar(value=widget_supported() and (HERE / "windows-widget").is_dir())
        self.v_mode = tk.StringVar(value="bar")
        self.v_purge = tk.BooleanVar(value=False)
        self.page = 0
        self.done_dir = None
        self.widget_ok = False

        side = tk.Canvas(r, width=170, height=360, bg=DARK, highlightthickness=0)
        side.place(x=0, y=0)
        for y, row in enumerate(ART):
            for x, ch in enumerate(row):
                if ch != ".":
                    side.create_rectangle(26 + x * 8, 60 + y * 8, 34 + x * 8, 68 + y * 8, width=0, fill=ORANGE if ch == "O" else "#2a1f1b")
        side.create_text(85, 215, text=NAME, fill="white", font=("Segoe UI", 16, "bold"))
        side.create_text(85, 242, text=tr("s.sidebar"), fill="#b9b2a8", font=("Segoe UI", 9), justify="center")
        side.create_text(85, 330, text="v%s" % VERSION, fill="#8d867c", font=("Segoe UI", 8))
        self.body = tk.Frame(r, bg="white")
        self.body.place(x=185, y=15, width=400, height=330)
        bar = tk.Frame(r, bg="#f0f0f0")
        bar.place(x=0, y=360, width=600, height=40)
        self.btn_cancel = ttk.Button(bar, text=tr("s.cancel"), command=r.destroy)
        self.btn_cancel.pack(side="right", padx=10, pady=7)
        self.btn_next = ttk.Button(bar, text=tr("s.next"), command=self.next)
        self.btn_next.pack(side="right", pady=7)
        self.btn_back = ttk.Button(bar, text=tr("s.back"), command=self.back)
        self.btn_back.pack(side="right", padx=6, pady=7)
        self.show()

    # --- paginas ---
    def clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def label(self, text, size=9, bold=False, pad=(0, 6), color="black"):
        tk.Label(self.body, text=text, bg="white", fg=color, font=("Segoe UI", size, "bold" if bold else "normal"),
                 justify="left", wraplength=390, anchor="w").pack(anchor="w", pady=pad)

    def show(self):
        self.clear()
        self.btn_back.state(["!disabled" if self.page > 0 and self.page < 3 else "disabled"])
        self.btn_next.configure(text=tr("s.next"))
        if self.uninstall:
            return self.show_uninstall()
        if self.page == 0:
            self.label(tr("s.welcome", NAME), 13, True, (6, 10))
            self.label(tr("s.welcome1"), pad=(0, 8))
            self.label(tr("s.welcome2"), pad=(0, 8))
            self.label(tr("s.welcome3", sys.version.split()[0]), color="#555")
        elif self.page == 1:
            self.label(tr("s.opts"), 13, True, (6, 8))
            f = tk.Frame(self.body, bg="white")
            f.pack(fill="x")
            ttk.Entry(f, textvariable=self.dir).pack(side="left", fill="x", expand=True)
            ttk.Button(f, text=tr("s.browse"), command=self.browse).pack(side="left", padx=(6, 0))
            for text, var in ((tr("s.opt_start"), self.v_start), (tr("s.opt_desktop"), self.v_desktop),
                              (tr("s.opt_auto"), self.v_auto), (tr("s.opt_weather"), self.v_weather)):
                ttk.Checkbutton(self.body, text=text, variable=var).pack(anchor="w", pady=2)
            if widget_supported() and (HERE / "windows-widget").is_dir():
                ttk.Checkbutton(self.body, text=tr("s.opt_widget"), variable=self.v_widget).pack(anchor="w", pady=2)
            tk.Label(self.body, text=tr("s.look"), bg="white", font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))
            fm = tk.Frame(self.body, bg="white")
            fm.pack(anchor="w")
            ttk.Radiobutton(fm, text=tr("s.look_bar"), variable=self.v_mode, value="bar").pack(side="left")
            ttk.Radiobutton(fm, text=tr("s.look_card"), variable=self.v_mode, value="card").pack(side="left", padx=12)
        elif self.page == 2:
            self.label(tr("s.ready"), 13, True, (6, 8))
            yn = lambda v: tr("s.yes") if v.get() else tr("s.no")  # noqa: E731
            lines = [tr("s.sum_dir", self.dir.get()),
                     tr("s.sum_shortcuts", a=yn(self.v_start), b=yn(self.v_desktop)),
                     tr("s.sum_auto", yn(self.v_auto)),
                     tr("s.sum_widget", yn(self.v_widget)),
                     tr("s.sum_weather", a=yn(self.v_weather), b=tr("s.bar") if self.v_mode.get() == "bar" else tr("s.card"))]
            for ln in lines:
                self.label(ln, pad=(0, 3))
            if self.v_widget.get():
                self.label(tr("s.widget_note"), color="#a05a00", pad=(8, 0))
            self.label(tr("s.close_note", NAME), color="#555", pad=(10, 0))
            self.btn_next.configure(text=tr("s.install"))
        elif self.page == 3:
            self.label(tr("s.done"), 13, True, (6, 8))
            self.label(tr("s.done_body", app=NAME, dir=self.done_dir), pad=(0, 8))
            self.label(tr("s.done_tip"), color="#555")
            if self.widget_ok:
                self.label(tr("s.done_widget"), color="#a05a00", pad=(8, 0))
            ttk.Checkbutton(self.body, text=tr("s.launch_now", NAME), variable=self.v_launch).pack(anchor="w", pady=10)
            self.btn_next.configure(text=tr("s.finish"))
            self.btn_cancel.state(["disabled"])

    def show_uninstall(self):
        self.btn_back.state(["disabled"])
        if self.page == 0:
            self.label(tr("s.un_title", NAME), 13, True, (6, 10))
            self.label(tr("s.un_body"), pad=(0, 8))
            ttk.Checkbutton(self.body, text=tr("s.un_purge"), variable=self.v_purge).pack(anchor="w", pady=6)
            self.btn_next.configure(text=tr("s.uninstall"))
        else:
            self.label(tr("s.un_done"), 13, True, (6, 10))
            self.label(tr("s.un_done_body", NAME))
            self.btn_next.configure(text=tr("s.finish"))
            self.btn_cancel.state(["disabled"])

    def browse(self):
        d = filedialog.askdirectory(parent=self.root, initialdir=self.dir.get())
        if d:
            self.dir.set(str(Path(d) / APP) if Path(d).name != APP else d)

    # --- navegacao ---
    def back(self):
        if self.page > 0:
            self.page -= 1
            self.show()

    def next(self):
        if self.uninstall:
            if self.page == 0:
                try:
                    do_uninstall(self.v_purge.get())
                except Exception as ex:  # noqa: BLE001
                    messagebox.showerror(NAME, tr("s.err_uninstall", ex))
                    return
                self.page = 1
                return self.show()
            return self.root.destroy()
        if self.page < 2:
            self.page += 1
            return self.show()
        if self.page == 2:
            return self.run_install()
        if self.v_launch.get() and self.done_dir:
            launch(self.done_dir)
        self.root.destroy()

    def run_install(self):
        self.clear()
        self.btn_next.state(["disabled"])
        self.btn_back.state(["disabled"])
        self.btn_cancel.state(["disabled"])
        self.label(tr("s.installing"), 13, True, (6, 8))
        pb = ttk.Progressbar(self.body, maximum=100, length=380)
        pb.pack(pady=8)
        log = tk.Text(self.body, height=9, width=48, font=("Consolas", 8), bg="#f7f7f7", relief="flat")
        log.pack()

        def step(v):
            pb["value"] = v
            self.root.update()

        def lg(msg):
            log.insert("end", msg + "\n")
            log.see("end")
            self.root.update()

        opts = dict(dir=self.dir.get(), startmenu=self.v_start.get(), desktop=self.v_desktop.get(), autostart=self.v_auto.get(),
                    weather=self.v_weather.get(), mode=self.v_mode.get(), widget=self.v_widget.get())
        try:
            self.done_dir = do_install(opts, lg, step, self.root.update,
                                       lambda m: messagebox.showinfo(NAME, m, parent=self.root))
            self.widget_ok = bool(opts.get("widget_ok"))
        except Exception as ex:  # noqa: BLE001
            messagebox.showerror(NAME, tr("s.err_install", ex))
            self.btn_cancel.state(["!disabled"])
            self.btn_next.state(["!disabled"])
            self.page = 2
            return self.show()
        self.btn_next.state(["!disabled"])
        self.page = 3
        self.show()


def main():
    i18n.set_lang(i18n.detect())
    ap = argparse.ArgumentParser(description="%s installer" % NAME)
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--silent", action="store_true")
    ap.add_argument("--dir", default=str(default_dir()))
    ap.add_argument("--autostart", dest="autostart", action="store_true", default=True)
    ap.add_argument("--no-autostart", dest="autostart", action="store_false")
    ap.add_argument("--no-startmenu", dest="startmenu", action="store_false", default=True)
    ap.add_argument("--desktop", dest="desktop", action="store_true", default=True, help=argparse.SUPPRESS)  # compat: agora e o padrao
    ap.add_argument("--no-desktop", dest="desktop", action="store_false")
    ap.add_argument("--mode", choices=["bar", "card"], default="bar")
    ap.add_argument("--no-weather", dest="weather", action="store_false", default=True)
    ap.add_argument("--widget", dest="widget", action="store_true", default=False)
    ap.add_argument("--no-launch", dest="launch", action="store_false", default=True)
    ap.add_argument("--purge", action="store_true")
    a = ap.parse_args()
    if a.silent:
        if a.uninstall:
            do_uninstall(a.purge)
        else:
            dest = do_install(dict(vars(a), silent=True))
            if a.launch:
                launch(dest)
        return
    w = Wizard(uninstall=a.uninstall)
    w.root.mainloop()


if __name__ == "__main__":
    main()
