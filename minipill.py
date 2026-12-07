"""PETAI: mini pilula. Janelinha minuscula, sempre no topo, com o mascote animado e "5h: 37% | W: 63%".
Pensada para ficar em cima da barra de titulo/sistema, camuflada. Usa os mesmos SVGs animados do app.
Arraste para mover; botao direito: tamanho, voltar para a barra, sair; duplo clique volta para a barra."""
from datetime import datetime, timezone
import tkinter as tk
import tkinter.font as tkfont

import claudebar as cb

KEY = "#010203"          # cor "transparente" do Windows (cantos da pilula)
BG, FG, MUTED = "#1f1b17", "#d9d2c9", "#8d847a"
OK, WARN, CRIT = "#4cc58b", "#eab04a", "#ef6a5c"
# recorte do corpo do mascote dentro do viewBox original (240x220): x 30..166, y 66..160
CROP_X, CROP_Y, CROP_W, CROP_H = 30.0, 66.0, 136.0, 94.0
PAD_L, PAD_T = 22.0, 70.0   # folga (em unidades do SVG) a esquerda e acima do corpo para as animacoes
SIZES = {"xs": 8, "s": 9, "m": 11}   # pontos da fonte


class _Scene:
    """Cena minima que o MiniSprite do app espera (canvas, root e area de recorte)."""

    def __init__(self, c, root, sx, sy, w, h):
        self.c, self.root, self.sx, self.sy_, self.scw, self.sch = c, root, sx, sy, w, h


class MiniPill:
    def __init__(self, app, MiniSprite, tr=lambda k, *a: k):
        self.app, self.MiniSprite, self.tr = app, MiniSprite, tr
        self.size = app.cfg.get("pill_size", "s")
        if self.size not in SIZES:
            self.size = "s"
        self.win = tk.Toplevel(app.root)
        w = self.win
        w.overrideredirect(True)
        w.configure(bg=KEY)
        try:
            w.attributes("-transparentcolor", KEY)
            w.attributes("-alpha", 0.94)
        except tk.TclError:
            pass
        w.attributes("-topmost", True)
        self.c = tk.Canvas(w, bg=KEY, highlightthickness=0, bd=0)
        self.c.pack()
        self.ms, self.cur, self.text, self.drag, self.job = None, None, None, None, None
        self.font = None
        self.menu = tk.Menu(w, tearoff=0)
        self.size_var = tk.StringVar(value=self.size)
        sm = tk.Menu(self.menu, tearoff=0)
        for key, lab in (("xs", "pill.xs"), ("s", "pill.s"), ("m", "pill.m")):
            sm.add_radiobutton(label=tr(lab), value=key, variable=self.size_var, command=lambda: self.set_size(self.size_var.get()))
        self.menu.add_cascade(label=tr("pill.size"), menu=sm)
        self.reset_var = tk.BooleanVar(value=bool(app.cfg.get("pill_reset", True)))
        self.menu.add_checkbutton(label=tr("pill.reset"), variable=self.reset_var, command=self.toggle_reset)
        self.menu.add_command(label=tr("pill.back"), command=app.pill_off)
        self.menu.add_command(label=tr("m.quit"), command=app.quit)
        c = self.c
        c.bind("<ButtonPress-1>", self.on_down)
        c.bind("<B1-Motion>", self.on_move)
        c.bind("<ButtonRelease-1>", self.on_up)
        c.bind("<Double-Button-1>", lambda e: app.pill_off())
        c.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))
        self.place_initial()
        self.refresh(force=True)
        self.tick()

    # ---- geometria ----
    def place_initial(self):
        a = self.app
        x, y = a.cfg.get("pill_x"), a.cfg.get("pill_y")
        self.win.update_idletasks()
        w = self.win.winfo_reqwidth()
        if x is None or not (a.vx - 40 <= x < a.vx + a.vw - 20 and a.vy - 10 <= y < a.vy + a.vh - 10):
            x, y = a.vx + (a.vw - w) // 2, a.vy + 2
        self.win.geometry("+%d+%d" % (x, y))

    def toggle_reset(self):
        self.app.cfg["pill_reset"] = bool(self.reset_var.get())
        self.app.save()
        self.refresh(force=True)

    def set_size(self, key):
        self.size = key
        self.app.cfg["pill_size"] = key
        self.app.save()
        self.refresh(force=True)

    # ---- conteudo ----
    def reset_at(self, key):
        """Horario de reset (datetime UTC) da janela 'five_hour' ou 'seven_day'; None se desconhecido/expirado."""
        a = self.app
        now = datetime.now(timezone.utc)
        w = cb.window_of(a.data, key) if a.data else None
        r = w[1] if w else None
        if r is None and key == "five_hour" and a.local and a.local.get("active"):
            r = a.local.get("reset")
        return r if r is not None and r > now else None

    @staticmethod
    def left(r):
        s = int((r - datetime.now(timezone.utc)).total_seconds())
        d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
        return "%dd %dh" % (d, h) if d else "%dh %02dm" % (h, m) if h else "%dm" % m

    def parts(self):
        """[(texto, cor)] de cada janela: verde ate 60%, amarelo acima de 60%, vermelho acima de 80%.
        Modo reset (padrao): tempo que falta para o reset da sessao (ex.: 2h 14m) e da semana (ex.: 4d 5h)."""
        reset_mode = self.app.cfg.get("pill_reset", True)
        out = []
        for name, pct, _reset, real in self.app.usage_segments():
            col = CRIT if pct > 80 else WARN if pct > 60 else OK
            mark = "" if real else "~"
            if reset_mode:
                r = self.reset_at("five_hour" if name == "5h" else "seven_day")
                if r is None:
                    lab = "--"
                else:
                    lab = self.left(r)  # tempo que falta para o reset (sessao e semana)
                out.append(("%s · %d%%%s" % (lab, round(pct), mark), col))
            else:
                out.append(("%s: %d%%%s" % ("W" if name == "7d" else name, round(pct), mark), col))
        return out or [("-", MUTED)]

    def sprite_name(self):
        return self.app.cur_name or "idle"

    def refresh(self, force=False):
        parts, name = self.parts(), self.sprite_name()
        text = repr(parts)
        if not force and text == self.text and name == self.cur:
            return
        pts = SIZES[self.size]
        if self.font is None or self.font.cget("size") != pts:
            self.font = tkfont.Font(family="Consolas", size=pts, weight="bold")
        self.text, self.cur = text, name
        c = self.c
        c.delete("all")
        if self.ms:
            self.ms.alive = False
            if self.ms.job:
                try:
                    self.app.root.after_cancel(self.ms.job)
                except tk.TclError:
                    pass
            self.ms = None
        fh = self.font.metrics("linespace")
        padx, pady = max(5, fh // 2), max(2, fh // 6)
        H = round(fh * 1.35)                                  # altura do mascote
        s = H / CROP_H
        pw = round(CROP_W * s)                                # largura do mascote
        dot = max(4, fh // 3)
        sep = " | "
        widths = [dot + 5 + self.font.measure(t) for t, _ in parts]
        L, T = round(PAD_L * s), round(PAD_T * s)          # folga a esquerda / em cima (so o mascote ocupa)
        gap = 4 + round(26 * s)                            # espaco a direita do corpo: bracos/notebook nao cobrem a bolinha
        pillw = padx + pw + gap + sum(widths) + self.font.measure(sep) * (len(parts) - 1) + padx
        Ht = H + 2 * pady
        W, TH = L + pillw, T + Ht
        c.configure(width=W, height=TH)
        r = Ht // 2
        c.create_oval(L, T, L + Ht, T + Ht, fill=BG, outline="")
        c.create_oval(W - Ht, T, W, T + Ht, fill=BG, outline="")
        c.create_rectangle(L + r, T, W - r, T + Ht, fill=BG, outline="")
        spr = self.app.sprite(name)
        scene = _Scene(c, self.win, 0, 0, W, TH)            # o mascote pode sair da pilula (bracos, notebook, Zzz)
        ms = self.MiniSprite(scene, spr, "pillpet")
        ms.build(L + padx - (CROP_X - spr.vx) * s, T + pady - (CROP_Y - spr.vy) * s, s * spr.vw, layer="pillpet")
        self.ms = ms
        x = L + padx + pw + gap
        ty = T + Ht / 2
        for i, (t, col) in enumerate(parts):
            if i:
                c.create_text(x, ty, text=sep, fill=MUTED, font=self.font, anchor="w")
                x += self.font.measure(sep)
            c.create_oval(x, ty - dot / 2, x + dot, ty + dot / 2, fill=col, outline="")
            c.create_text(x + dot + 5, ty, text=t, fill=FG, font=self.font, anchor="w")
            x += widths[i]
        self.win.geometry("%dx%d" % (W, TH))

    def keep_on_top(self):
        """A barra de tarefas do Windows tambem e 'sempre no topo': quando ela recebe um clique passa por cima da pill.
        Reafirma o topo a cada tick (sem roubar o foco). Nao briga com o menu Iniciar/busca/flyouts abertos."""
        try:
            import ctypes
            u = ctypes.windll.user32
            from ctypes import wintypes as W
            u.GetForegroundWindow.restype = W.HWND
            u.GetParent.restype = W.HWND
            u.GetParent.argtypes = [W.HWND]
            u.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            fg = u.GetForegroundWindow()
            buf = ctypes.create_unicode_buffer(64)
            u.GetClassNameW(fg, buf, 64)
            if buf.value in ("Windows.UI.Core.CoreWindow", "XamlExplorerHostIslandWindow", "#32768"):
                cloaked = ctypes.c_int(0)  # o Iniciar fechado continua 'em primeiro plano', mas oculto (cloaked)
                ctypes.windll.dwmapi.DwmGetWindowAttribute(fg, 14, ctypes.byref(cloaked), 4)
                if not cloaked.value and u.IsWindowVisible(fg):
                    return
            hwnd = u.GetParent(self.win.winfo_id()) or self.win.winfo_id()
            # HWND_TOPMOST (-1 como HWND de 64 bits), SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER
            u.SetWindowPos(hwnd, W.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0200)
        except Exception:  # noqa: BLE001
            pass

    def tick(self):
        try:
            self.refresh()
            if not self.drag:
                self.keep_on_top()
            self.job = self.win.after(700, self.tick)
        except tk.TclError:
            pass

    # ---- arrastar ----
    def on_down(self, e):
        self.drag = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())

    def on_move(self, e):
        if self.drag:
            self.win.geometry("+%d+%d" % (e.x_root - self.drag[0], e.y_root - self.drag[1]))

    def on_up(self, _e):
        if self.drag:
            self.drag = None
            self.app.cfg["pill_x"], self.app.cfg["pill_y"] = self.win.winfo_x(), self.win.winfo_y()
            self.app.save()

    def close(self):
        try:
            if self.job:
                self.win.after_cancel(self.job)
            if self.ms:
                self.ms.alive = False
            self.win.destroy()
        except tk.TclError:
            pass
