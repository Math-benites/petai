"""PETAI: mini pilula. Janelinha minuscula, sempre no topo, com o mascote animado e "5h: 37% | W: 63%".
Pensada para ficar em cima da barra de titulo/sistema, camuflada. Usa os mesmos SVGs animados do app.
Arraste para mover; botao direito: tamanho, tempo de reset e demais opcoes do app."""
from datetime import datetime, timezone
from math import ceil
import tkinter as tk
import tkinter.font as tkfont

KEY = "#010203"          # cor "transparente" do Windows (cantos da pilula)
BG, FG, MUTED = "#1f1b17", "#d9d2c9", "#8d847a"
BUBBLE, BUBBLE_LINE, BUBBLE_FG = "#fbf5e9", "#c9bda8", "#2b2620"   # balao de fala
OK, WARN, CRIT = "#4cc58b", "#eab04a", "#ef6a5c"
# recorte do corpo do mascote dentro do viewBox original (240x220): x 30..166, y 66..160
CROP_X, CROP_Y, CROP_W, CROP_H = 30.0, 66.0, 136.0, 94.0
PAD_L, PAD_T = 22.0, 70.0   # folga (em unidades do SVG) a esquerda e acima do corpo para as animacoes
SIZES = {"xs": 8, "s": 9, "m": 11}   # pontos da fonte
MAX_HELPERS = 18


def helper_formation(count):
    """Colunas, escala e nome da formação pelo total de subagentes ativos."""
    if count > 10:
        return 6, 0.42, "Exército"
    if count > 3:
        return ceil(count / 2), 0.5, "Esquadrão"
    return max(1, count), 0.62, ""


class _Scene:
    """Cena minima que o MiniSprite do app espera (canvas, root e area de recorte)."""

    def __init__(self, c, root, sx, sy, w, h):
        self.c, self.root, self.sx, self.sy_, self.scw, self.sch = c, root, sx, sy, w, h


class MiniPill:
    def __init__(self, app, MiniSprite, tr, src):
        self.app, self.MiniSprite, self.tr, self.src = app, MiniSprite, tr, src
        self.pre = src.prefix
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
        self.hms = []
        self.up = 0              # altura do balao de fala acima da pilula (a janela sobe esse tanto; a pilula nao se mexe)
        self.shown = None        # posicao exibida quando empurrada para nao cobrir a outra pilula (self.xy = a salva)
        self.vis = (0, 0, 0, 0)  # parte visivel dentro da janela: x0, y0, x1, y1
        self.font = None
        self.menu = tk.Menu(w, tearoff=0)
        self.size_var = tk.StringVar(value=self.size)
        sm = tk.Menu(self.menu, tearoff=0)
        for key, lab in (("xs", "pill.xs"), ("s", "pill.s"), ("m", "pill.m")):
            sm.add_radiobutton(label=tr(lab), value=key, variable=self.size_var, command=lambda: self.set_size(self.size_var.get()))
        self.menu.add_cascade(label=tr("pill.size"), menu=sm)
        self.reset_var = tk.BooleanVar(value=bool(app.cfg.get("pill_reset", True)))
        self.menu.add_checkbutton(label=tr("pill.reset"), variable=self.reset_var, command=self.toggle_reset)
        app.extend_menu(self.menu)
        c = self.c
        c.bind("<ButtonPress-1>", self.on_down)
        c.bind("<B1-Motion>", self.on_move)
        c.bind("<ButtonRelease-1>", self.on_up)
        c.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))
        self.place_initial()
        self.refresh(force=True)
        self.tick()
        self.win.after(150, self.reposition)  # a 1a janela do Tk ignora o geometry dado antes de ser mostrada

    # ---- geometria ----
    def place_initial(self):
        a = self.app
        x, y = a.cfg.get(self.pre + "x"), a.cfg.get(self.pre + "y")
        self.win.update_idletasks()
        w = self.win.winfo_reqwidth()
        if x is None or y is None or not (a.vx - 40 <= x < a.vx + a.vw - 20 and a.vy - 10 <= y < a.vy + a.vh - 10):
            x, y = (a.sw - w) // 2, 2          # monitor principal, centrado no topo
            if self.src.key == "codex":        # Codex: logo abaixo da pilula do Claude
                y += 58
        self.xy = (x, y)
        self.win.geometry("+%d+%d" % (x, y))

    def at(self):
        x, y = self.shown or self.xy
        return x, y - self.up

    def reposition(self):
        try:
            self.win.geometry("+%d+%d" % self.at())
        except tk.TclError:
            pass

    def toggle_reset(self):
        self.app.cfg["pill_reset"] = bool(self.reset_var.get())
        self.app.save()
        self.app.refresh_pills()

    def set_size(self, key):
        self.app.cfg["pill_size"] = key
        self.app.save()
        self.app.refresh_pills()

    # ---- conteudo ----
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
        for name, pct, reset, real in self.src.segs():
            col = CRIT if pct > 80 else WARN if pct > 60 else OK
            mark = "" if real else "~"
            if reset_mode:
                lab = self.left(reset) if reset and reset > datetime.now(timezone.utc) else "--"
                out.append(("%s · %d%%%s" % (lab, round(pct), mark), col))
            else:
                out.append(("%s: %d%%%s" % ("W" if name == "7d" else name, round(pct), mark), col))
        return out or [("-", MUTED)]

    def sprite_name(self):
        return self.src.sprite_name() or "idle"

    def refresh(self, force=False):
        k = self.app.cfg.get("pill_size", "s")
        self.size = k if k in SIZES else "s"
        self.size_var.set(self.size)
        self.reset_var.set(bool(self.app.cfg.get("pill_reset", True)))
        parts, name = self.parts(), self.sprite_name()
        helpers = self.src.helpers() if hasattr(self.src, "helpers") else []
        shown = sorted(helpers, key=lambda h: h["id"])[:MAX_HELPERS]
        count = len(helpers)
        speech = (self.src.speech() if hasattr(self.src, "speech") else None) or ""
        speech = speech[:70]
        text = (parts, [(h["id"], h["state"]) for h in shown], count, speech)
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
        self.stop_helpers()
        fh = self.font.metrics("linespace")
        padx, pady = max(5, fh // 2), max(2, fh // 6)
        H = round(fh * 1.35)                                  # altura do mascote
        s = H / CROP_H
        pw = round(CROP_W * s)                                # largura do mascote
        dot = max(4, fh // 3)
        sep = " | "
        widths = [dot + 5 + self.font.measure(t) for t, _ in parts]
        L, T = round(PAD_L * s), round(PAD_T * s)          # folga a esquerda / em cima (so o mascote ocupa)
        bh = fh + 6                                        # balao de fala (piadas): em cima, ou embaixo se faltar tela
        B = bh + 8 if speech else 0
        below = bool(B) and (self.shown or self.xy)[1] - B < self.app.vy
        if B and not below:
            T += B
        gap = 4 + round(26 * s)                            # espaco a direita do corpo: bracos/notebook nao cobrem a bolinha
        columns, helper_scale, formation = helper_formation(count)
        rows = ceil(len(shown) / columns)
        hs = s * helper_scale
        hstep = round(200 * hs)                            # folga lateral para objetos e bracos
        row_step = round(155 * hs)                         # espaço para acessórios acima de cada fileira
        caption = f"{formation} · {count}" if formation else ""
        if count > MAX_HELPERS:
            caption += f" (+{count - MAX_HELPERS})"
        hzone = max(columns * hstep, self.font.measure(caption) + 6) if shown else 0
        pillw = padx + pw + gap + hzone + sum(widths) + self.font.measure(sep) * (len(parts) - 1) + padx
        helper_height = rows * row_step + fh + pady if formation else 0
        Ht = max(H, helper_height) + 2 * pady
        PR = L + pillw                                     # borda direita da pilula
        bw = self.font.measure(speech) + 18 if speech else 0
        W, TH = max(PR, bw + 2), T + Ht + (B if below else 0)
        c.configure(width=W, height=TH)
        r = (H + 2 * pady) // 2
        for left in (L, PR - 2 * r):
            c.create_oval(left, T, left + 2 * r, T + 2 * r, fill=BG, outline="")
            c.create_oval(left, T + Ht - 2 * r, left + 2 * r, T + Ht, fill=BG, outline="")
        c.create_rectangle(L, T + r, PR, T + Ht - r, fill=BG, outline="")
        c.create_rectangle(L + r, T, PR - r, T + Ht, fill=BG, outline="")
        if speech:
            tx = L + padx + pw // 2
            y0 = T + Ht + 7 if below else 2
            c.create_rectangle(2, y0, bw, y0 + bh, fill=BUBBLE, outline=BUBBLE_LINE)
            ty0, ty1 = (y0 - 5, y0) if below else (y0 + bh, y0 + bh + 6)
            c.create_polygon(tx - 4, y0 if below else y0 + bh, tx + 4, y0 if below else y0 + bh, tx, ty0 if below else ty1,
                             fill=BUBBLE, outline=BUBBLE_LINE)
            c.create_line(tx - 3, y0 if below else y0 + bh, tx + 3, y0 if below else y0 + bh, fill=BUBBLE)
            c.create_text(bw // 2 + 1, y0 + bh / 2, text=speech, fill=BUBBLE_FG, font=self.font)
        self.up = 0 if below else B
        spr = self.src.sprite(name)
        scene = _Scene(c, self.win, 0, 0, W, TH)            # o mascote pode sair da pilula (bracos, notebook, Zzz)
        ms = self.MiniSprite(scene, spr, "pillpet")
        ms.build(L + padx - (CROP_X - spr.vx) * s, T + pady - (CROP_Y - spr.vy) * s, s * spr.vw, layer="pillpet")
        self.ms = ms
        x = L + padx + pw + gap
        ty = T + pady + H / 2
        bottom = T + pady + H                              # base do corpo do mascote principal
        for i, h in enumerate(shown):
            row, col = divmod(i, columns)
            row_count = min(columns, len(shown) - row * columns)
            hx = x + (hzone - row_count * hstep) / 2 + col * hstep + (hstep - CROP_W * hs) / 2
            hy = T + pady + (row + 1) * row_step if formation else bottom
            hspr = self.src.helper_sprite(h, i)
            hm = self.MiniSprite(scene, hspr, "pillhp%d" % i)
            hm.idx = i % len(hspr.timeline)
            hm.build(hx - (CROP_X - hspr.vx) * hs, hy - CROP_H * hs - (CROP_Y - hspr.vy) * hs, hs * hspr.vw,
                     layer="pillhelper")
            self.hms.append(hm)
        if caption:
            c.create_text(x + hzone / 2, T + pady + rows * row_step + fh / 2 + pady,
                          text=caption, fill=FG, font=self.font)
        x += hzone
        for i, (t, col) in enumerate(parts):
            if i:
                c.create_text(x, ty, text=sep, fill=MUTED, font=self.font, anchor="w")
                x += self.font.measure(sep)
            c.create_oval(x, ty - dot / 2, x + dot, ty + dot / 2, fill=col, outline="")
            c.create_text(x + dot + 5, ty, text=t, fill=FG, font=self.font, anchor="w")
            x += widths[i]
        self.vis = (L, T, PR, T + Ht)
        self.win.geometry("%dx%d+%d+%d" % ((W, TH) + self.at()))
        self.win.update_idletasks()
        self.reposition()                                  # o Tk perde o Y quando o tamanho muda junto: reaplica so a posicao
        if hasattr(self.app, "arrange_pills"):
            self.app.arrange_pills()

    def avoid(self, other):
        """Se a parte visivel desta pilula encosta na da outra, vai para o lado dela; senao volta para a posicao salva."""
        if self.drag or other.drag:
            return
        x, y = self.xy[0], self.xy[1] - self.up
        l, t, r, b = self.vis
        ox, oy = other.at()
        ol, ot, orr, ob = other.vis
        A = (x + l, y + t, x + r, y + b)
        B = (ox + ol, oy + ot, ox + orr, oy + ob)
        want = None
        if A[0] < B[2] and B[0] < A[2] and A[1] < B[3] and B[1] < A[3]:
            if A[0] >= B[0]:
                nx = B[2] + 6 - l                          # a direita da outra
                if nx + r > self.app.vx + self.app.vw:      # sem espaco: vai para a esquerda
                    nx = B[0] - 6 - r
            else:
                nx = B[0] - 6 - r
            want = (nx, y)
        if want != self.shown:
            self.shown = want
            try:
                self.win.geometry("+%d+%d" % self.at())
            except tk.TclError:
                pass

    def stop_helpers(self):
        for hm in self.hms:
            hm.alive = False
            if hm.job:
                try:
                    self.app.root.after_cancel(hm.job)
                except tk.TclError:
                    pass
        self.hms = []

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
            self.shown = None
            self.xy = (e.x_root - self.drag[0], e.y_root - self.drag[1] + self.up)
            self.win.geometry("+%d+%d" % self.xy)

    def on_up(self, _e):
        if self.drag:
            self.drag = None
            self.app.cfg[self.pre + "x"], self.app.cfg[self.pre + "y"] = self.win.winfo_x(), self.win.winfo_y() + self.up
            self.app.save()
            if hasattr(self.app, "arrange_pills"):
                self.app.arrange_pills()

    def close(self):
        try:
            if self.job:
                self.win.after_cancel(self.job)
            if self.ms:
                self.ms.alive = False
            self.stop_helpers()
            self.win.destroy()
        except tk.TclError:
            pass
