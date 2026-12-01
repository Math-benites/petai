"""Instalador (wizard) do ClaudePet para Windows. So biblioteca padrao, sem direitos de administrador.

Duplo clique:        instala (assistente passo a passo)
setup.pyw --uninstall   desinstala (tambem aparece em "Aplicativos instalados")

Instalacao silenciosa (para TI / scripts):
  pythonw setup.pyw --silent [--dir CAMINHO] [--autostart|--no-autostart] [--no-startmenu] [--desktop]
                    [--mode bar|card] [--no-weather] [--no-launch]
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

APP = "ClaudePet"
try:
    VERSION = (Path(__file__).resolve().parent / "VERSION").read_text(encoding="utf-8").strip() or "1.0.0"
except OSError:
    VERSION = "1.0.0"
PUBLISHER = "Math-benites"
FILES = ["claudepet.pyw", "claudebar.py", "tray.py", "updater.py", "setup.pyw", "README.md", "LICENSE", "VERSION"]
DIRS = ["pet-assets"]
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
    return Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP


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
    """Fecha instancias em execucao do ClaudePet (necessario para atualizar/remover arquivos em uso)."""
    ps("Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' OR Name='python.exe'\" | "
       "Where-Object { $_.CommandLine -like '*claudepet.pyw*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")


# ---------- registro ----------
def reg_set_run(on, dest):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, '"%s" "%s"' % (pythonw(), dest / "claudepet.pyw"))
        else:
            try:
                winreg.DeleteValue(k, APP)
            except OSError:
                pass


def reg_autostart():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP)
        return True
    except OSError:
        return False


def reg_write_uninstall(dest, size_kb):
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
        for name, val in (("DisplayName", APP), ("DisplayVersion", VERSION), ("Publisher", PUBLISHER),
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
        raise RuntimeError("Arquivos do programa nao encontrados ao lado do instalador: " + ", ".join(missing))


def do_install(opts, log=print, step=lambda *_: None):
    check_source()
    dest = Path(opts["dir"]).expanduser()
    log("Fechando o %s em execução (se houver)..." % APP)
    stop_running()
    step(10)
    log("Copiando arquivos para %s" % dest)
    dest.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        if (HERE / f).resolve() != (dest / f).resolve():
            shutil.copy2(HERE / f, dest / f)
    for d in DIRS:
        if (HERE / d).resolve() != (dest / d).resolve():
            shutil.copytree(HERE / d, dest / d, dirs_exist_ok=True)
    make_ico(dest / "claudepet.ico")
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
        log("Criando atalhos no Menu Iniciar")
        sm = start_menu_dir()
        make_shortcut(sm / (APP + ".lnk"), pw, '"%s"' % script, dest, ico, "Barra de uso do Claude com mascote")
        make_shortcut(sm / ("Desinstalar %s.lnk" % APP), pw, '"%s" --uninstall' % (dest / "setup.pyw"), dest, ico, "Desinstalar o " + APP)
    step(70)
    if opts["desktop"]:
        log("Criando atalho na Área de Trabalho")
        desk = folder("Desktop")
        if str(desk):
            make_shortcut(desk / (APP + ".lnk"), pw, '"%s"' % script, dest, ico, "Barra de uso do Claude com mascote")
    step(80)
    reg_set_run(bool(opts["autostart"]), dest)
    log("Iniciar com o Windows: %s" % ("ligado" if opts["autostart"] else "desligado"))
    size = sum(p.stat().st_size for p in dest.rglob("*") if p.is_file()) // 1024
    reg_write_uninstall(dest, size)
    log("Registrado em Aplicativos instalados (desinstalação)")
    step(100)
    return dest


def do_uninstall(purge=False, log=print):
    dest = installed_dir() or HERE
    log("Fechando o %s..." % APP)
    stop_running()
    reg_set_run(False, dest)
    reg_remove_uninstall()
    shutil.rmtree(start_menu_dir(), ignore_errors=True)
    try:
        desk = folder("Desktop")
        if str(desk) and (desk / (APP + ".lnk")).exists():
            (desk / (APP + ".lnk")).unlink()
    except OSError:
        pass
    if purge:
        shutil.rmtree(cfg_path().parent, ignore_errors=True)
    shutil.rmtree(dest, ignore_errors=True)
    if dest.exists():  # setup.pyw em uso: remove logo depois que este processo terminar
        subprocess.Popen(["cmd", "/c", "ping -n 3 127.0.0.1 >nul & rmdir /s /q \"%s\"" % dest], creationflags=NO_WINDOW)
    log("Desinstalado.")


def launch(dest):
    subprocess.Popen([str(pythonw()), str(dest / "claudepet.pyw")], cwd=str(dest), creationflags=NO_WINDOW)


# ---------- assistente (GUI) ----------
class Wizard:
    def __init__(self, uninstall=False):
        self.uninstall = uninstall
        self.root = tk.Tk()
        r = self.root
        r.title("%s - %s" % (APP, "Desinstalar" if uninstall else "Instalação"))
        r.geometry("600x400")
        r.resizable(False, False)
        r.configure(bg="white")
        st = ttk.Style(r)
        for s in ("TCheckbutton", "TRadiobutton"):
            st.configure(s, background="white")
        self.dir = tk.StringVar(value=str(installed_dir() or default_dir()))
        self.v_start = tk.BooleanVar(value=True)
        self.v_desktop = tk.BooleanVar(value=False)
        self.v_auto = tk.BooleanVar(value=True)
        self.v_launch = tk.BooleanVar(value=True)
        self.v_weather = tk.BooleanVar(value=True)
        self.v_mode = tk.StringVar(value="bar")
        self.v_purge = tk.BooleanVar(value=False)
        self.page = 0
        self.done_dir = None

        side = tk.Canvas(r, width=170, height=360, bg=DARK, highlightthickness=0)
        side.place(x=0, y=0)
        for y, row in enumerate(ART):
            for x, ch in enumerate(row):
                if ch != ".":
                    side.create_rectangle(26 + x * 8, 60 + y * 8, 34 + x * 8, 68 + y * 8, width=0, fill=ORANGE if ch == "O" else "#2a1f1b")
        side.create_text(85, 215, text=APP, fill="white", font=("Segoe UI", 16, "bold"))
        side.create_text(85, 242, text="Barra de uso do Claude\ncom mascote", fill="#b9b2a8", font=("Segoe UI", 9), justify="center")
        side.create_text(85, 330, text="v%s" % VERSION, fill="#8d867c", font=("Segoe UI", 8))
        self.body = tk.Frame(r, bg="white")
        self.body.place(x=185, y=15, width=400, height=330)
        bar = tk.Frame(r, bg="#f0f0f0")
        bar.place(x=0, y=360, width=600, height=40)
        self.btn_cancel = ttk.Button(bar, text="Cancelar", command=r.destroy)
        self.btn_cancel.pack(side="right", padx=10, pady=7)
        self.btn_next = ttk.Button(bar, text="Avançar >", command=self.next)
        self.btn_next.pack(side="right", pady=7)
        self.btn_back = ttk.Button(bar, text="< Voltar", command=self.back)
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
        self.btn_next.configure(text="Avançar >")
        if self.uninstall:
            return self.show_uninstall()
        if self.page == 0:
            self.label("Bem-vindo ao assistente do %s" % APP, 13, True, (6, 10))
            self.label("Uma barra pequena e sempre visível com o uso do Claude Code (sessão de 5h e limite semanal), "
                       "um mascote que reage ao que o Claude está fazendo, clima real e efeitos.", pad=(0, 8))
            self.label("Este assistente instala só para o seu usuário: não pede administrador e não altera o sistema "
                       "fora da sua pasta de perfil. Fica na bandeja do Windows, ao lado do volume.", pad=(0, 8))
            self.label("Requisitos: Windows 10/11 e Python 3 (já detectado: %s)." % sys.version.split()[0], color="#555")
        elif self.page == 1:
            self.label("Local e opções", 13, True, (6, 8))
            f = tk.Frame(self.body, bg="white")
            f.pack(fill="x")
            ttk.Entry(f, textvariable=self.dir).pack(side="left", fill="x", expand=True)
            ttk.Button(f, text="Procurar...", command=self.browse).pack(side="left", padx=(6, 0))
            for text, var in (("Atalho no Menu Iniciar", self.v_start), ("Atalho na Área de Trabalho", self.v_desktop),
                              ("Iniciar com o Windows (recomendado)", self.v_auto),
                              ("Clima real na cena (usa localização aproximada pelo IP)", self.v_weather)):
                ttk.Checkbutton(self.body, text=text, variable=var).pack(anchor="w", pady=2)
            tk.Label(self.body, text="Aparência:", bg="white", font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))
            fm = tk.Frame(self.body, bg="white")
            fm.pack(anchor="w")
            ttk.Radiobutton(fm, text="Barra no topo da tela", variable=self.v_mode, value="bar").pack(side="left")
            ttk.Radiobutton(fm, text="Cartão no canto", variable=self.v_mode, value="card").pack(side="left", padx=12)
        elif self.page == 2:
            self.label("Pronto para instalar", 13, True, (6, 8))
            lines = ["Pasta: %s" % self.dir.get(),
                     "Menu Iniciar: %s    Área de Trabalho: %s" % ("sim" if self.v_start.get() else "não", "sim" if self.v_desktop.get() else "não"),
                     "Iniciar com o Windows: %s" % ("sim" if self.v_auto.get() else "não"),
                     "Clima real: %s    Aparência: %s" % ("sim" if self.v_weather.get() else "não", "barra" if self.v_mode.get() == "bar" else "cartão")]
            for ln in lines:
                self.label(ln, pad=(0, 3))
            self.label("Se o %s já estiver aberto, ele será fechado para atualizar os arquivos." % APP, color="#555", pad=(10, 0))
            self.btn_next.configure(text="Instalar")
        elif self.page == 3:
            self.label("Instalação concluída", 13, True, (6, 8))
            self.label("O %s foi instalado em:\n%s" % (APP, self.done_dir), pad=(0, 8))
            self.label("Dica: clique no botão – da barra para minimizar para a bandeja; o botão direito no ícone da bandeja "
                       "abre o menu. Para desinstalar: Configurações > Aplicativos instalados.", color="#555")
            ttk.Checkbutton(self.body, text="Abrir o %s agora" % APP, variable=self.v_launch).pack(anchor="w", pady=10)
            self.btn_next.configure(text="Concluir")
            self.btn_cancel.state(["disabled"])

    def show_uninstall(self):
        self.btn_back.state(["disabled"])
        if self.page == 0:
            self.label("Desinstalar o %s" % APP, 13, True, (6, 10))
            self.label("Isto fecha o programa e remove os arquivos, os atalhos e a inicialização com o Windows.", pad=(0, 8))
            ttk.Checkbutton(self.body, text="Remover também as configurações (%APPDATA%\\ClaudeBar)", variable=self.v_purge).pack(anchor="w", pady=6)
            self.btn_next.configure(text="Desinstalar")
        else:
            self.label("Desinstalado", 13, True, (6, 10))
            self.label("O %s foi removido." % APP)
            self.btn_next.configure(text="Concluir")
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
                    messagebox.showerror(APP, "Falha ao desinstalar:\n%s" % ex)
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
        self.label("Instalando...", 13, True, (6, 8))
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
                    weather=self.v_weather.get(), mode=self.v_mode.get())
        try:
            self.done_dir = do_install(opts, lg, step)
        except Exception as ex:  # noqa: BLE001
            messagebox.showerror(APP, "Falha na instalação:\n%s" % ex)
            self.btn_cancel.state(["!disabled"])
            self.btn_next.state(["!disabled"])
            self.page = 2
            return self.show()
        self.btn_next.state(["!disabled"])
        self.page = 3
        self.show()


def main():
    ap = argparse.ArgumentParser(description="Instalador do %s" % APP)
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--silent", action="store_true")
    ap.add_argument("--dir", default=str(default_dir()))
    ap.add_argument("--autostart", dest="autostart", action="store_true", default=True)
    ap.add_argument("--no-autostart", dest="autostart", action="store_false")
    ap.add_argument("--no-startmenu", dest="startmenu", action="store_false", default=True)
    ap.add_argument("--desktop", action="store_true")
    ap.add_argument("--mode", choices=["bar", "card"], default="bar")
    ap.add_argument("--no-weather", dest="weather", action="store_false", default=True)
    ap.add_argument("--no-launch", dest="launch", action="store_false", default=True)
    ap.add_argument("--purge", action="store_true")
    a = ap.parse_args()
    if a.silent:
        if a.uninstall:
            do_uninstall(a.purge)
        else:
            dest = do_install(vars(a))
            if a.launch:
                launch(dest)
        return
    w = Wizard(uninstall=a.uninstall)
    w.root.mainloop()


if __name__ == "__main__":
    main()
