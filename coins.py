"""PETAI: token-coins (carteira), pilha de moedas por faixa de cor e itens da loja (pixel art por cima do mascote).

Regra das moedas: 1 token-coin a cada 100% de uso da sessao de 5 h, SOMADO entre resets (25% + 25% + 50% = 1 moeda).
Uma carteira por IA (claude / codex). So conta o uso novo: a primeira leitura vira so a linha de base (sem retroativo).
Semana de 7 dias nao conta (seria contar o mesmo uso duas vezes)."""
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


def item_rects(item, cx, y_px, unit_px_per_sprite, flip=False):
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
            out.append((left + i * u, top + j * u, (k - i) * u, u, item["pal"][ch]))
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


# ---------------------------------------------------------------- janela da loja
def open_shop(app):
    """Janela da loja (Toplevel). 'app' e o Pet: usa app.root, app.cfg, app.save(), app.wallet_changed()."""
    import tkinter as tk
    from i18n import t as tr
    if getattr(app, "shop_win", None):
        try:
            app.shop_win.deiconify()
            app.shop_win.lift()
            return
        except tk.TclError:
            app.shop_win = None
    win = tk.Toplevel(app.root)
    app.shop_win = win
    win.title(tr("shop.title"))
    win.configure(bg="#1f1d1b")
    win.attributes("-topmost", True)
    win.resizable(False, False)
    state = {"tool": "claude" if app.claude_on or not app.codex_on else "codex"}
    BG, FG, DIM = "#1f1d1b", "#e8e2d9", "#9a9187"

    head = tk.Frame(win, bg=BG)
    head.pack(fill="x", padx=12, pady=(10, 4))
    tabs = {}
    body = tk.Frame(win, bg=BG)
    coins_lbl = tk.Label(win, bg=BG, fg="#f2c230", font=("Segoe UI", 12, "bold"))

    def refresh():
        for t_, b in tabs.items():
            b.configure(relief="sunken" if t_ == state["tool"] else "raised", bg="#3a3530" if t_ == state["tool"] else "#2a2724")
        tool = state["tool"]
        w = wallet(app.cfg, tool)
        coins_lbl.configure(text=tr("shop.coins", w["coins"]))
        for ch in body.winfo_children():
            ch.destroy()
        for it in ITEMS:
            row = tk.Frame(body, bg=BG)
            row.pack(fill="x", pady=2)
            cv = tk.Canvas(row, width=70, height=34, bg="#8a8378", highlightthickness=0)
            cv.pack(side="left", padx=(0, 8))
            for (x, y, ww, hh, col) in item_rects(it, 35, 30 if it["slot"] == "head" else 6, 0.3):
                cv.create_rectangle(x, y, x + ww, y + hh, fill=col, width=0)
            tk.Label(row, text=tr("item." + it["id"]), bg=BG, fg=FG, width=22, anchor="w", font=("Segoe UI", 10)).pack(side="left")
            owned, worn = it["id"] in w["owned"], it["id"] in w["worn"]
            if not owned:
                lack = it["price"] - w["coins"]
                txt = "%s · %d" % (tr("shop.buy"), it["price"]) if lack <= 0 else tr("shop.need", lack)
                b = tk.Button(row, text=txt, width=14, state="normal" if lack <= 0 else "disabled",
                              command=lambda i=it["id"]: act("buy", i))
            else:
                b = tk.Button(row, text=tr("shop.unequip") if worn else tr("shop.equip"), width=14,
                              bg="#355c3a" if worn else "#2a2724", fg=FG, command=lambda i=it["id"]: act("wear", i))
            b.pack(side="right")

    def act(kind, item_id):
        tool = state["tool"]
        if kind == "buy":
            if buy(app.cfg, tool, item_id):
                toggle_wear(app.cfg, tool, item_id)  # compra ja veste
        else:
            toggle_wear(app.cfg, tool, item_id)
        app.save()
        app.wallet_changed()
        refresh()

    def pick(t_):
        state["tool"] = t_
        refresh()

    for t_, label in (("claude", "Claude"), ("codex", "Codex")):
        b = tk.Button(head, text=label, width=12, fg=FG, bd=2, command=lambda x=t_: pick(x))
        b.pack(side="left", padx=(0, 6))
        tabs[t_] = b
    coins_lbl.pack(anchor="w", padx=14)
    body.pack(fill="x", padx=12, pady=6)
    tk.Label(win, text=tr("shop.hint"), bg=BG, fg=DIM, font=("Segoe UI", 9), wraplength=420, justify="left").pack(padx=12, pady=(0, 10), anchor="w")
    refresh()

    def on_close():
        app.shop_win = None
        win.destroy()

    win.protocol("WM_DELETE_WINDOW", on_close)
    app.root.update_idletasks()
    win.geometry("+%d+%d" % (max(0, app.root.winfo_x() + 20), max(0, app.root.winfo_y() + 40)))
