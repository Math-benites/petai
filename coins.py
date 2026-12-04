"""PETAI: token-coins (carteira), pilha de moedas por faixa de cor e itens da loja (pixel art por cima do mascote).

Regra das moedas: 1 token-coin a cada 100% de uso da sessao de 5 h, SOMADO entre resets (25% + 25% + 50% = 1 moeda).
Uma carteira por IA (claude / codex). So conta o uso novo: a primeira leitura vira so a linha de base (sem retroativo).
Semana de 7 dias nao conta (seria contar o mesmo uso duas vezes)."""
import math
import time

TOOLS = ("claude", "codex")

# ---------------------------------------------------------------- carteira
def wallet(cfg, tool):
    w = cfg.setdefault("wallet", {}).setdefault(tool, {})
    w.setdefault("coins", 0)      # saldo gasto-aberto (ganhas - gastas)
    w.setdefault("earned", 0)     # total ganho (so informativo)
    w.setdefault("acc", 0.0)      # % acumulado ainda sem completar 100
    w.setdefault("last", None)    # ultimo % lido na janela atual
    w.setdefault("win", None)     # id da janela atual (reset arredondado a 10 min)
    w.setdefault("owned", [])
    w.setdefault("worn", [])
    return w


def window_id(resets_epoch):
    """O 'resets_at' da API varia na fracao de segundo entre chamadas: arredonda a 10 min para ser estavel."""
    return int(round(float(resets_epoch) / 600.0))


def accrue(cfg, tool, pct, resets_epoch, now=None):
    """Soma o uso novo da janela de 5 h. Retorna quantas moedas novas foram ganhas (0 na maioria das vezes)."""
    now = now or time.time()
    if pct is None or not resets_epoch or resets_epoch <= now:
        return 0  # janela ja expirou: o valor e velho
    w = wallet(cfg, tool)
    wid = window_id(resets_epoch)
    pct = max(0.0, min(100.0, float(pct)))
    if w["last"] is None or w["win"] is None:
        w["last"], w["win"] = pct, wid  # linha de base: nao paga o que ja foi usado antes
        return 0
    if wid != w["win"]:
        delta = pct  # janela nova: tudo que ja foi usado nela e novo
    else:
        delta = max(0.0, pct - w["last"])
    w["last"], w["win"] = pct, wid
    w["acc"] += min(delta, 100.0)
    n = int(w["acc"] // 100)
    if n:
        w["acc"] -= 100 * n
        w["coins"] += n
        w["earned"] += n
    return n


# ---------------------------------------------------------------- faixas (cor da pilha)
TIERS = [  # (a partir de, nome, borda, face, brilho)
    (0, "bronze", "#8a5a2b", "#c98a4b", "#e9b777"),
    (10, "silver", "#7c8794", "#c3ccd6", "#f0f4f8"),
    (30, "gold", "#b8860b", "#f2c230", "#fff0a0"),
    (60, "emerald", "#0f7a4a", "#2ed48a", "#b8ffe0"),
    (100, "diamond", "#3a4fd6", "#6fb8ff", "#e6f6ff"),
]


def tier_of(n):
    t = TIERS[0]
    for row in TIERS:
        if n >= row[0]:
            t = row
    return t


def tier_index(n):
    return TIERS.index(tier_of(n))


# ---------------------------------------------------------------- pilha em pixel art
# Sprites lidos de cima para baixo. O = contorno, H = brilho, F = face, M = meio-tom, R = borda escura.
COIN_TOP = [".OOOOO.", "OFHHFFO", "OHFFFMO"]          # face de cima de uma moeda deitada
COIN_EDGE = ["OFFFFMO", "OMMMMRO"]                     # borda (alterna: as moedas da torre ficam "listradas")
COIN_FOOT = [".OOOOO."]
COIN_STAND = [".OOO.", "OHHFO", "OHFMO", "OFFMO", "OFMRO", ".OOO."]  # moeda em pe, de frente
FLAT_ROWS = COIN_TOP + [COIN_EDGE[0]] + COIN_FOOT       # moeda solta (tambem a que cai do ceu)


def _mix(a, b, t):
    a, b = a.lstrip("#"), b.lstrip("#")
    ca = [int(a[i:i + 2], 16) for i in (0, 2, 4)]
    cb = [int(b[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(int(round(x + (y - x) * t)) for x, y in zip(ca, cb))


def coin_palette(n):
    """Cores da pilha pela faixa (bronze, prata, ouro, esmeralda, diamante)."""
    _, _, rim, face, shine = tier_of(n)
    return {"O": _mix(rim, "#000000", 0.55), "R": rim, "M": _mix(rim, face, 0.5), "F": face, "H": shine}


def _stack_rows(h):
    return COIN_TOP + [COIN_EDGE[k % 2] for k in range(h)] + COIN_FOOT


def pile_layout(n, seed=7):
    """Torres de moedas meio tortas + algumas soltas e uma em pe. Retorna (pixels, largura, altura).
    pixels: lista de (x, y_de_cima, largura_run, letra) em unidades de pixel; y=0 e o topo, a base fica em 'altura'."""
    import random as _r
    rnd = _r.Random(seed)
    n = max(1, min(int(n), 45))
    loose = min(3, n // 5)
    stand = 1 if n >= 6 else 0
    stacked = max(1, n - loose - stand)
    S = max(1, min(6, (stacked + 4) // 5))
    hs = [stacked // S + (1 if i < stacked % S else 0) for i in range(S)]
    for _ in range(S * 2):  # desiguala as torres sem mudar o total
        i, j = rnd.randrange(S), rnd.randrange(S)
        if i != j and hs[i] > 1:
            d = rnd.randint(1, max(1, hs[i] // 3))
            hs[i] -= d
            hs[j] += d
    hs.sort(reverse=True)
    back = hs[: (S + 1) // 2]  # as mais altas ficam atras
    front = hs[(S + 1) // 2:]
    items = []  # (x, base_y_acima_do_chao, rows)
    for k, h in enumerate(back):
        items.append((k * 7 + rnd.choice((0, 0, 1)), 2, _stack_rows(h)))
    for k, h in enumerate(front):
        items.append((4 + k * 7 + rnd.choice((-1, 0, 0)), 0, _stack_rows(h)))
    right = max(x + 7 for x, _, _ in items)
    if stand:
        items.append((right - 1, 0, COIN_STAND))
        right += 4
    for k in range(loose):  # soltas no chao, na frente
        x = rnd.choice((-5 + k, right - 2 + k * 3, 2 + k * 6))
        items.append((x, -1 if k % 2 else 0, FLAT_ROWS))
    grid = {}
    top = 0
    for x0, lift, rows in items:  # de tras para frente: a frente cobre
        H = len(rows)
        for j, row in enumerate(rows):
            y = -(lift + H - j)  # negativo = acima do chao
            top = min(top, y)
            for i, ch in enumerate(row):
                if ch != ".":
                    grid[(x0 + i, y)] = ch
    minx = min(x for x, _ in grid)
    out = []
    for y in sorted({y for _, y in grid}):
        xs = sorted(x for (x, yy) in grid if yy == y)
        i = 0
        while i < len(xs):
            k = i
            ch = grid[(xs[i], y)]
            while k + 1 < len(xs) and xs[k + 1] == xs[k] + 1 and grid[(xs[k + 1], y)] == ch:
                k += 1
            out.append((xs[i] - minx, y - top, xs[k] - xs[i] + 1, ch))
            i = k + 1
    width = max(x for x, _ in grid) - minx + 1
    return out, width, -top + 1


# ---------------------------------------------------------------- itens
# grade em pixel art: cada letra e uma cor da paleta, "." = vazio.
# slot: head / eyes / mouth / neck / ear.  span = largura em unidades do sprite (o corpo tem ~129);
# y = linha do sprite onde ancora (base do item em 'head', topo nos demais); o corpo comeca em y=70.
ITEMS = [
    dict(id="mustache", price=1, slot="mouth", span=62, y=97,
         rows=["..KKK.KKK..", "KKKKKKKKKKK", ".KK.....KK."], pal={"K": "#2a1a10"}),
    dict(id="shades", price=2, slot="eyes", span=104, y=74,
         rows=["KKKKKKKKKKKKK", "KKKKK...KKKKK", ".KKK.....KKK."], pal={"K": "#0b0b0e"}),
    dict(id="bowtie", price=2, slot="neck", span=64, y=112,
         rows=["RR.....RR", "RRRRKRRRR", "RR.....RR"], pal={"R": "#d9343f", "K": "#7a1219"}),
    dict(id="cap", price=3, slot="head", span=124, y=74,
         rows=[".BBBBBBBB......", "BBBBBBBBBB.....", "BWBBBBBBBBBBBBB", "DDDDDDDDDDDDDDD"],
         pal={"B": "#2f6fd6", "W": "#ffffff", "D": "#1c4590"}),
    dict(id="headphones", price=4, slot="ear", span=150, y=66,
         rows=["...KKKKKKKKK...", "..K.........K..", ".K...........K.", "GG...........GG", "GG...........GG", ".G...........G."],
         pal={"K": "#1b1b22", "G": "#e0503f"}),
    dict(id="sombrero", price=5, slot="head", span=158, y=74,
         rows=["......SSSSS......", "......SSSSS......", "......RYRYR......", ".....SSSSSSS.....",
               "BBBBBBBBBBBBBBBBB", ".BBBBBBBBBBBBBBB."],
         pal={"S": "#e6c26a", "R": "#d9343f", "Y": "#ffd84a", "B": "#d4a944"}),
    dict(id="tophat", price=6, slot="head", span=108, y=74,
         rows=["..KKKKKKK..", "..KKKKKKK..", "..KKKKKKK..", "..KRRRRRK..", "KKKKKKKKKKK"],
         pal={"K": "#1b1b2b", "R": "#c2453f"}),
    dict(id="wizard", price=8, slot="head", span=126, y=74,
         rows=["....P....", "...PPP...", "...PYP...", "..PPPPP..", ".PPPPPPP.", "PPPPPPPPP"],
         pal={"P": "#6a4bd6", "Y": "#ffd84a"}),
    dict(id="crown", price=10, slot="head", span=112, y=74,
         rows=["Y...Y...Y", "YY.YYY.YY", "YYYYYYYYY", "YRYYBYYRY", "YYYYYYYYY"],
         pal={"Y": "#ffd23f", "R": "#e0343f", "B": "#4aa3ff"}),
]
ITEM = {i["id"]: i for i in ITEMS}
SLOTS = ("head", "eyes", "mouth", "neck", "ear")


# O Codex e preto: itens escuros ganham outra cor para aparecer nele.
CODEX_MAP = {"#0b0b0e": "#ffffff", "#2a1a10": "#f0e0a0", "#1b1b2b": "#f2f2fa", "#1b1b22": "#f2f2fa", "#7a1219": "#ff9acb"}


def item_rects(item, cx, y_px, unit_px_per_sprite, flip=False, tool=None):
    """Retangulos (x, y, w, h, cor) do item. cx = centro (px); y_px = ancora (px); unit = px por unidade do sprite."""
    rows = item["rows"]
    cols = max(len(r) for r in rows)
    u = item["span"] * unit_px_per_sprite / cols
    h = len(rows) * u
    top = y_px - h if item["slot"] == "head" else y_px
    left = cx - cols * u / 2.0
    out = []
    for j, row in enumerate(rows):
        if flip:
            row = row[::-1]
        i = 0
        while i < len(row):
            ch = row[i]
            if ch == ".":
                i += 1
                continue
            k = i
            while k < len(row) and row[k] == ch:
                k += 1
            col = item["pal"][ch]
            if tool == "codex":
                col = CODEX_MAP.get(col, col)
            out.append((left + i * u, top + j * u, (k - i) * u, u, col))
            i = k
    return out


def buy(cfg, tool, item_id):
    """True se comprou (desconta moedas). Ja ter o item ou faltar moeda = False."""
    w = wallet(cfg, tool)
    it = ITEM.get(item_id)
    if not it or item_id in w["owned"] or w["coins"] < it["price"]:
        return False
    w["coins"] -= it["price"]
    w["owned"].append(item_id)
    return True


def toggle_wear(cfg, tool, item_id):
    """Veste/tira. Um item por slot: vestir outro do mesmo slot troca. Retorna True se ficou vestido."""
    w = wallet(cfg, tool)
    it = ITEM.get(item_id)
    if not it or item_id not in w["owned"]:
        return False
    if item_id in w["worn"]:
        w["worn"].remove(item_id)
        return False
    w["worn"] = [x for x in w["worn"] if ITEM.get(x, {}).get("slot") != it["slot"]]
    w["worn"].append(item_id)
    return True


def worn_items(cfg, tool):
    w = wallet(cfg, tool)
    return [ITEM[i] for i in w["worn"] if i in ITEM]


# ---------------------------------------------------------------- loja (painel desenhado no proprio canvas, sem janela)
PW, PH = 312, 288
GOLD, DARK = "#d9a441", "#1c1713"
COIN = [".KKKK.", "KYYYYK", "KYGGYK", "KYGYYK", "KYYYYK", ".KKKK."]
LIGHTER = {"#d9a441": "#f2c230", "#3d6b47": "#4f8a5b", "#254a30": "#2f6040", "#3b2c1c": "#4d3a25", "#241c15": "#33281d"}


def _work_area(px, py):
    """Area util do monitor onde o ponto esta (multi-monitor); cai para a tela primaria."""
    try:
        import ctypes
        from ctypes import wintypes

        class MI(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("rc", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]
        u = ctypes.windll.user32
        u.MonitorFromPoint.restype = ctypes.c_void_p
        hm = u.MonitorFromPoint(wintypes.POINT(int(px), int(py)), 2)  # MONITOR_DEFAULTTONEAREST
        mi = MI()
        mi.cb = ctypes.sizeof(MI)
        if u.GetMonitorInfoW(ctypes.c_void_p(hm), ctypes.byref(mi)):
            w = mi.work
            return w.left, w.top, w.right, w.bottom
    except Exception:  # noqa: BLE001
        pass
    return None


def _place(r):
    """Posicao da loja colada no pet: abaixo dele (ou acima se nao couber), no mesmo monitor."""
    px, py, pw, ph = r.winfo_x(), r.winfo_y(), r.winfo_width(), r.winfo_height()
    L, T, R, B = _work_area(px + pw // 2, py + ph // 2) or (0, 0, r.winfo_screenwidth(), r.winfo_screenheight())
    x = max(L, min(px, R - PW))
    if py + ph + 6 + PH <= B:
        y = py + ph + 6
    elif py - 6 - PH >= T:
        y = py - 6 - PH
    else:  # sem espaco em cima/embaixo: ao lado
        y = max(T, min(py, B - PH))
        x = px + pw + 6 if px + pw + 6 + PW <= R else max(L, px - 6 - PW)
    return x, y


class Shop:
    """Painel da loja sobre o canvas do pet. Abre/fecha no lugar (a janela cresce so o necessario)."""

    def __init__(self, app):
        import tkinter as tk
        self.app, self.hits, self.hov, self.card, self.burst, self.job = app, [], None, None, {}, None
        self.tool = "claude" if app.claude_on or not app.codex_on else "codex"
        self.t0 = time.time()
        r = app.root
        r.update_idletasks()
        x, y = _place(r)
        win = self.win = tk.Toplevel(r)
        win.overrideredirect(True)  # flutuante: sem moldura e sem botao na barra de tarefas
        win.attributes("-topmost", True)
        win.geometry("%dx%d+%d+%d" % (PW, PH, x, y))
        win.configure(bg=DARK)
        self.cv = tk.Canvas(win, width=PW, height=PH, bg=DARK, highlightthickness=0, bd=0)
        self.cv.pack()
        self.cv.bind("<Motion>", lambda e: self.hover(e.x, e.y))
        self.cv.bind("<ButtonPress-1>", self.press)
        self.cv.bind("<B1-Motion>", self.drag)
        self.cv.bind("<ButtonRelease-1>", lambda e: self.click(e.x, e.y) if not self.moved else None)
        win.bind("<Escape>", lambda e: self.close())
        self.moved, self.d0 = False, (0, 0)
        win.focus_set()
        self.tick()

    def press(self, e):
        self.moved = False
        self.d0 = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y(), e.x, e.y)

    def drag(self, e):
        if self._hit(self.d0[2], self.d0[3]) is not None:
            return
        if abs(e.x - self.d0[2]) + abs(e.y - self.d0[3]) > 4:
            self.moved = True
        if self.moved:
            self.win.geometry("+%d+%d" % (e.x_root - self.d0[0], e.y_root - self.d0[1]))

    # -- ciclo
    def tick(self):
        try:
            self.draw()
            self.job = self.app.root.after(60, self.tick)
        except Exception:  # noqa: BLE001
            self.job = None

    def close(self, restore=True):
        app = self.app
        if self.job:
            try:
                app.root.after_cancel(self.job)
            except Exception:  # noqa: BLE001
                pass
            self.job = None
        app.shop = None
        try:
            self.win.destroy()
        except Exception:  # noqa: BLE001
            pass

    # -- desenho
    def _r(self, x0, y0, x1, y1, fill, outline="", stipple=""):
        kw = dict(fill=fill, width=1 if outline else 0, tags="shop")
        if outline:
            kw["outline"] = outline
        if stipple:
            kw["stipple"] = stipple
        self.cv.create_rectangle(x0, y0, x1, y1, **kw)

    def _coin(self, x, y, dim=False):
        pal = {"K": "#4a3a28", "Y": "#7a6a55", "G": "#8a7a65"} if dim else {"K": "#5a3a1a", "Y": "#f2c230", "G": "#fff0a0"}
        for j, row in enumerate(COIN):
            for i, ch in enumerate(row):
                if ch != ".":
                    self._r(x + i, y + j, x + i + 1, y + j + 1, pal[ch])

    def _btn(self, x0, y0, x1, y1, fill, key, label=None, fg="#1c1713", price=None, dim=False, outline=""):
        app = self.app
        if self.hov == key and fill in LIGHTER:
            fill = LIGHTER[fill]
        self._r(x0, y0 + 1, x1, y1 + 1, "#0d0a07")  # sombra
        self._r(x0, y0, x1, y1, fill, outline)
        if not dim:
            self._r(x0 + 1, y0 + 1, x1 - 1, y0 + 2, "#ffffff", stipple="gray25")
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        if price is not None:
            tw = 9 + 7 * len(str(price))
            self._coin(cx - tw / 2.0, cy - 3, dim)
            self.cv.create_text(cx - tw / 2.0 + 10, cy, text=str(price), anchor="w", fill=fg, font=app.f_mono_s, tags="shop")
        else:
            self.cv.create_text(cx, cy, text=label, fill=fg, font=app.f_mono_s, tags="shop")
        self.hits.append((x0, y0, x1, y1, key))

    def draw(self):
        app, c = self.app, self.cv
        from i18n import t as tr
        c.delete("shop")
        self.hits = []
        t = time.time() - self.t0
        w = wallet(app.cfg, self.tool)
        self._r(0, 0, PW - 1, PH - 1, DARK, GOLD)
        self._r(1, 1, PW - 1, 32, "#2a2119")
        # abas
        for i, (tool, label, dot) in enumerate((("claude", "Claude", "#e07a5f"), ("codex", "Codex", "#4aa3ff"))):
            x = 8 + i * 74
            on = tool == self.tool
            self._btn(x, 7, x + 68, 27, "#3b2c1c" if on else "#241c15", ("tab", tool), "   " + label,
                      fg="#f4e9d8" if on else "#8a7a65", outline=GOLD if on else "#4a3a28", dim=True)
            self._r(x + 7, 15, x + 11, 19, dot)
        # saldo
        self._coin(166, 13)
        c.create_text(177, 17, text=str(w["coins"]), anchor="w", fill="#f2c230", font=app.f_mono_s, tags="shop")
        # fechar
        self._btn(PW - 26, 8, PW - 8, 26, "#3b2c1c", ("close", 0), "x", fg="#e8e2d9", dim=True, outline="#4a3a28")
        # cartoes
        cw, ch = 94, 76
        for n, it in enumerate(ITEMS):
            x = 8 + (n % 3) * (cw + 6)
            y = 38 + (n // 3) * (ch + 6)
            owned, worn = it["id"] in w["owned"], it["id"] in w["worn"]
            can = (not owned) and w["coins"] >= it["price"]
            edge = "#4cd37a" if worn else (GOLD if can else ("#8a6a3a" if owned else "#3a2d20"))
            self._r(x, y, x + cw, y + ch, "#2a2119", edge)
            self._r(x + 4, y + 4, x + cw - 4, y + 42, "#5f574b")
            amp = 2.0 if (owned or can) else 1.0
            bob = math.sin(t * 3.0 + n) * amp
            if self.card == n:  # mouse em cima: o item pula
                bob = -abs(math.sin(t * 7.0)) * 5
            ay = (y + 38 if it["slot"] == "head" else y + 14) + int(round(bob))
            for (rx, ry, rw, rh, col) in item_rects(it, x + cw / 2.0, ay, 0.29, tool=self.tool):
                self._r(rx, ry, rx + rw, ry + rh, col, stipple="" if (owned or can) else "gray50")
            if worn:  # brilho que passa pelo item vestido
                ph = (t * 0.8 + n * 0.21) % 1.6
                if ph < 1.0:
                    gx = x + 6 + ph * (cw - 12)
                    self._r(gx, y + 6, gx + 3, y + 40, "#ffffff", stipple="gray25")
            if can or self.card == n:  # brilhinhos
                for k in range(3):
                    ph = (t * 1.3 + n * 0.37 + k * 0.33) % 1.0
                    if ph < 0.45:
                        sx_, sy_ = x + 10 + (k * 29 + n * 7) % (cw - 22), y + 8 + (k * 11 + n * 5) % 26
                        a = 1 if ph < 0.22 else 0
                        self._r(sx_ - a, sy_, sx_ + a + 1, sy_ + 1, "#fff0a0")
                        self._r(sx_, sy_ - a, sx_ + 1, sy_ + a + 1, "#fff0a0")
            b0 = self.burst.get(it["id"])
            if b0 is not None:
                bt = time.time() - b0
                if bt > 0.8:
                    self.burst.pop(it["id"], None)
                else:
                    for k in range(10):
                        ang = k * 0.628
                        rr = 4 + bt * 40
                        px, py = x + cw / 2.0 + math.cos(ang) * rr, y + 22 + math.sin(ang) * rr * 0.6
                        self._r(px, py, px + 2, py + 2, "#fff0a0" if k % 2 else "#f2c230")
            c.create_text(x + cw / 2.0, y + 49, text=tr("item." + it["id"]), fill="#e8e2d9" if (owned or can) else "#8a7a65",
                          font=app.f_tiny, tags="shop")
            b = (x + 6, y + 56, x + cw - 6, y + 71)
            if worn:
                self._btn(*b, "#254a30", ("wear", it["id"]), tr("shop.unequip"), fg="#bff0cc", outline="#4cd37a")
            elif owned:
                self._btn(*b, "#3d6b47", ("wear", it["id"]), tr("shop.equip"), fg="#eafff0")
            elif can:
                self._btn(*b, GOLD, ("buy", it["id"]), price=it["price"])
            else:
                self._btn(*b, "#2f261c", ("buy", it["id"]), price=it["price"], fg="#7a6a55", dim=True)

    # -- mouse
    def _hit(self, x, y):
        for (x0, y0, x1, y1, key) in reversed(self.hits):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return key
        return None

    def hover(self, x, y):
        self.hov = self._hit(x, y)
        self.card = None
        for n in range(len(ITEMS)):
            x0, y0 = 8 + (n % 3) * 100, 38 + (n // 3) * 82
            if x0 <= x <= x0 + 94 and y0 <= y <= y0 + 76:
                self.card = n
        self.cv.configure(cursor="hand2" if (self.hov or self.card is not None) else "")

    def click(self, x, y):
        """True se o clique caiu no painel (consumido)."""
        if not (0 <= x <= PW and 0 <= y <= PH):
            return False
        key = self._hit(x, y)
        app = self.app
        if not key:
            return True
        kind, arg = key
        if kind == "close":
            self.close()
        elif kind == "tab":
            self.tool = arg
        else:
            if kind == "buy":
                if buy(app.cfg, self.tool, arg):
                    toggle_wear(app.cfg, self.tool, arg)
                    self.burst[arg] = time.time()
            else:
                toggle_wear(app.cfg, self.tool, arg)
            app.save()
            app.wallet_changed()
        return True


def open_shop(app):
    """Abre (ou fecha) a loja: painel no proprio canvas, sem janela extra."""
    cur = getattr(app, "shop", None)
    if cur:
        cur.close()
    else:
        app.shop = Shop(app)
