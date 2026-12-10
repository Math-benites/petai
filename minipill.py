"""PETAI: mini pilula. Janelinha minuscula, sempre no topo, com o mascote animado e "5h: 37% | W: 63%".
Pensada para ficar em cima da barra de titulo/sistema, camuflada. Usa os mesmos SVGs animados do app.
Arraste para mover; botao direito: tamanho, tempo de reset e demais opcoes do app."""
from datetime import datetime, timezone
from math import ceil, cos, sin, tau
from textwrap import wrap
from time import monotonic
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
VISIBLE_HELPERS = 3
HELPER_ROTATION_SECONDS = 4
HELPER_SLIDE = (0.9, 0.8, 0.6, 0.4)
# Retângulos em unidades de pixel art: fuzil, granada e tanque em miniatura.
HELPER_GEAR = (
    ((0, 2, 12, 4, "#657164"), (1, 1, 8, 2, "#a5b4a0"), (0, 4, 3, 5, "#91623e"),
     (5, 4, 7, 6, "#657164")),
    ((2, 0, 5, 2, "#f8b657"), (1, 2, 7, 6, "#789b55"), (2, 6, 6, 7, "#527141"),
     (2, 3, 3, 5, "#bad17b")),
    ((0, 5, 13, 8, "#3b4c48"), (1, 3, 12, 6, "#97a760"), (4, 1, 9, 4, "#c1ca86"),
     (8, 2, 14, 3, "#c1ca86"), (2, 6, 4, 7, "#97a760"), (6, 6, 8, 7, "#97a760"),
     (10, 6, 12, 7, "#97a760")),
)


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
        self.helper_ids = set()
        self.helper_rotation_started = None
        self.helper_slide_job = None
        self.helper_centers = []
        self.helper_floor = 0
        self.flare = None
        self.caption_text = None
        self.caption_started = 0
        self.caption_job = None
        self.up = 0              # altura do balao de fala acima da pilula (a janela sobe esse tanto; a pilula nao se mexe)
        self.shown = None        # posicao exibida quando empurrada para nao cobrir a outra pilula (self.xy = a salva)
        self.vis = (0, 0, 0, 0)  # parte visivel dentro da janela: x0, y0, x1, y1
        self.font = None
        self.queue_font = None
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
        if hasattr(self.src, "finished_helpers"):
            finished = self.src.finished_helpers() & self.helper_ids
            if finished:
                self.launch_flare(finished)
        self.helper_ids = {h["id"] for h in helpers}
        helpers = sorted(helpers, key=lambda h: h["id"])
        start = 0
        if len(helpers) > VISIBLE_HELPERS:
            now = monotonic()
            if self.helper_rotation_started is None:
                self.helper_rotation_started = now
            pages = ceil(len(helpers) / VISIBLE_HELPERS)
            page = int((now - self.helper_rotation_started) // HELPER_ROTATION_SECONDS) % pages
            # A última página reaproveita lugares para manter todos os três ocupados.
            start = min(page * VISIBLE_HELPERS, len(helpers) - VISIBLE_HELPERS)
        else:
            self.helper_rotation_started = None
        shown = helpers[start:start + VISIBLE_HELPERS]
        queued = len(helpers) - len(shown)
        speech = (self.src.speech() if hasattr(self.src, "speech") else None) or ""
        speech = speech[:70]
        squad_speech = self.src.squad_speech() if shown and hasattr(self.src, "squad_speech") else None
        if squad_speech != self.caption_text:
            self.caption_text = squad_speech
            self.caption_started = monotonic()
        text = (parts, [(h["id"], h["state"]) for h in shown], start, queued, speech, squad_speech)
        if not force and text == self.text and name == self.cur:
            return
        if not force and self.text and queued and self.text[3] and start != self.text[2]:
            if self.helper_slide_job is None:
                self.slide_helpers(HELPER_SLIDE, self.swap_helpers)
            return
        pts = SIZES[self.size]
        if self.font is None or self.font.cget("size") != pts:
            self.font = tkfont.Font(family="Consolas", size=pts, weight="bold")
            self.queue_font = tkfont.Font(family="Consolas", size=max(7, pts - 2), weight="bold")
        self.text, self.cur = text, name
        c = self.c
        self.stop_squad_caption()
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
        hs = s * 0.62
        hstep = round(200 * hs)                            # folga lateral para objetos e bracos
        hzone = len(shown) * hstep
        queue_label = f"+{queued}" if queued else ""
        badge_width = min(self.queue_font.measure(queue_label) + 4, hzone / 2) if queued else 0
        helper_width = hzone - badge_width
        if queued:
            hs *= helper_width / hzone
            hstep = helper_width / len(shown)
        pillw = padx + pw + gap + hzone + sum(widths) + self.font.measure(sep) * (len(parts) - 1) + padx
        Ht = H + 2 * pady
        PR = L + pillw                                     # borda direita da pilula
        bw = self.font.measure(speech) + 18 if speech else 0
        W, TH = max(PR, bw + 2), T + Ht + (B if below else 0)
        c.configure(width=W, height=TH)
        r = Ht // 2
        c.create_oval(L, T, L + Ht, T + Ht, fill=BG, outline="")
        c.create_oval(PR - Ht, T, PR, T + Ht, fill=BG, outline="")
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
        ty = T + Ht / 2
        bottom = T + pady + H                              # base do corpo do mascote principal
        self.helper_floor = bottom
        helper_top = T + self.queue_font.metrics("linespace") if squad_speech else T
        if squad_speech:
            hs = min(hs, (bottom - helper_top) / CROP_H)
        helper_scene = _Scene(c, self.win, x, helper_top, helper_width, bottom - helper_top)
        self.helper_centers = []
        gear_scale = min(max(1, round(s * 4)), hstep / 22)
        for i in range(len(shown)):
            hx = x + i * hstep + (hstep - CROP_W * hs) / 2
            slot = start + i
            hspr = self.src.helper_sprite(slot)
            hm = self.MiniSprite(helper_scene, hspr, "pillhp%d" % i)
            hm.idx = (start + i) % len(hspr.timeline)
            hm.build(hx - (CROP_X - hspr.vx) * hs, bottom - CROP_H * hs - (CROP_Y - hspr.vy) * hs, hs * hspr.vw,
                     layer="pillhelper")
            self.hms.append(hm)
            gx = min(hx + CROP_W * hs / 2, x + (i + 1) * hstep - 14 * gear_scale)
            gy = bottom - 8 * gear_scale
            self.helper_centers.append((gx, gy))
            for x0, y0, x1, y1, color in HELPER_GEAR[slot % len(HELPER_GEAR)]:
                c.create_rectangle(gx + x0 * gear_scale, gy + y0 * gear_scale,
                                   gx + x1 * gear_scale, gy + y1 * gear_scale,
                                   fill=color, width=0, tags="pillhelper")
        if squad_speech:
            self.draw_squad_caption(x, T, helper_width)
        x += hzone
        if queued:
            c.create_text(x - badge_width / 2, ty, text=queue_label, fill=WARN, font=self.queue_font)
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
        if self.helper_slide_job is not None:
            self.win.after_cancel(self.helper_slide_job)
            self.helper_slide_job = None
        for hm in self.hms:
            hm.alive = False
            if hm.job:
                try:
                    self.app.root.after_cancel(hm.job)
                except tk.TclError:
                    pass
        self.hms = []

    def stop_squad_caption(self):
        if self.caption_job is not None:
            self.win.after_cancel(self.caption_job)
            self.caption_job = None

    def draw_squad_caption(self, x, top, width):
        columns = max(1, int((width - 4) / self.queue_font.measure("M")))
        chunks = wrap(self.caption_text, width=columns, break_on_hyphens=False)
        item = self.c.create_text(x + width / 2, top, anchor="n", fill=FG,
                                  font=self.queue_font, tags="squad_caption")
        interval = 4.2 / len(chunks)

        def update():
            self.caption_job = None
            elapsed = monotonic() - self.caption_started
            index = min(len(chunks) - 1, int(elapsed / interval))
            self.c.itemconfigure(item, text=chunks[index])
            if index + 1 < len(chunks):
                delay = max(1, ceil(((index + 1) * interval - elapsed) * 1000))
                self.caption_job = self.win.after(delay, update)

        update()

    def slide_helpers(self, scales, done=None, previous=1):
        self.helper_slide_job = None
        if scales:
            scale = scales[0]
            self.c.scale("pillhelper", 0, self.helper_floor, 1, scale / previous)
            self.helper_slide_job = self.win.after(24, self.slide_helpers, scales[1:], done, scale)
        elif done:
            done()

    def swap_helpers(self):
        self.refresh(force=True)
        self.slide_helpers(tuple(reversed(HELPER_SLIDE)) + (1,))

    def launch_flare(self, finished):
        if self.flare is not None or not self.helper_centers:
            return
        visible = [agent for agent, _ in self.text[1]]
        index = next((i for i, agent in enumerate(visible) if agent in finished), 0)
        x, _ = self.helper_centers[index]
        started = monotonic()

        def frame():
            elapsed = monotonic() - started
            self.c.delete("pillflare")
            if elapsed >= 0.9:
                self.flare = None
                return

            left, top, right, bottom = self.vis
            radius = (bottom - top) / 2
            x0, x1 = left + radius + 2, right - radius - 2
            y0, y1 = top + 2, bottom - 2
            center_x = max(x0, min(x1, x))
            peak_y = y0 + (y1 - y0) * 0.32

            def spark(px, py, size, color):
                px = max(x0, min(x1, px))
                py = max(y0, min(y1, py))
                self.c.create_rectangle(max(x0, px - size), max(y0, py - size),
                                        min(x1, px + size), min(y1, py + size),
                                        fill=color, width=0, tags="pillflare")

            if elapsed < 0.32:
                py = y1 + (peak_y - y1) * (elapsed / 0.32)
                spark(center_x, py + 4, 1, "#ed6345")
                spark(center_x, py + 2, 1, "#ffab50")
                spark(center_x, py, 2, "#fff398")
            else:
                progress = (elapsed - 0.32) / 0.58
                for i in range(12):
                    angle = tau * i / 12
                    px = center_x + cos(angle) * radius * 1.35 * progress
                    py = peak_y + sin(angle) * radius * progress * 0.6 + 4 * progress ** 2
                    color = ("#fff398", "#ffab50", "#ed6345")[i % 3]
                    spark(px, py, 2 - progress, color)
            self.flare = self.win.after(20, frame)

        frame()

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
            if self.flare is not None:
                self.win.after_cancel(self.flare)
            self.stop_squad_caption()
            if self.ms:
                self.ms.alive = False
            self.stop_helpers()
            self.win.destroy()
        except tk.TclError:
            pass
