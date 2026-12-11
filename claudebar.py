"""ClaudeBar: painel de uso do Claude sempre no topo (sessao 5h + limites semanais).
Somente biblioteca padrao (tkinter). Rode com: pythonw claudebar.py
Duplo clique = alterna painel completo / barra compacta. Botao direito = menu.
Fonte real: GET api.anthropic.com/api/oauth/usage (token de ~/.claude/.credentials.json).
Fallback: estimativa local lendo ~/.claude/projects/**/*.jsonl (marcada com ~).
"""
import json
import os
import re
import threading
import time
import tkinter as tk
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tkinter import simpledialog

import i18n
from i18n import t as tr

HOME = Path.home()
PROJ = HOME / ".claude" / "projects"
CRED = HOME / ".claude" / ".credentials.json"
CFG_DIR = Path(os.environ.get("APPDATA", HOME)) / "ClaudeBar"
CFG = CFG_DIR / "config.json"
WINDOW = timedelta(hours=5)
W = 420
H_COMPACT = 62
ROW_H = 52

BG, TRACK, FG, FG2, LINE = "#202020", "#1b2a3a", "#f2f2f2", "#9a9a9a", "#3a3a3a"
BLUE, AMBER, RED = "#2d7fe0", "#f0b432", "#eb554b"
FONT = "Segoe UI"

RX_TS = re.compile(r'"timestamp":"([^"]+)"')
RX_ID = re.compile(r'"id":"(msg_[^"]+)"')
RX_REQ = re.compile(r'"requestId":"([^"]+)"')
RX_MODEL = re.compile(r'"model":"([^"]+)"')
RX_IN = re.compile(r'"input_tokens":(\d+)')
RX_OUT = re.compile(r'"output_tokens":(\d+)')
RX_CC = re.compile(r'"cache_creation_input_tokens":(\d+)')


# ---------- utilidades ----------
def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def round_min(dt):
    """16:59:59.7 -> 17:00 (como a UI do Claude mostra)."""
    dt = dt + timedelta(seconds=30)
    return dt.replace(second=0, microsecond=0)


def num(rx, s):
    m = rx.search(s)
    return int(m.group(1)) if m else 0


def fmt_tok(n):
    if n >= 1_000_000:
        return "%.1fM" % (n / 1_000_000)
    if n >= 1_000:
        return "%.0fk" % (n / 1_000)
    return str(int(n))


def fmt_dur(td):
    mins = max(int(td.total_seconds() // 60), 0)
    if mins >= 24 * 60:
        return "%dd %dh" % (mins // 1440, (mins % 1440) // 60)
    return "%dh%02dm" % (mins // 60, mins % 60)


def reset_text(rst, now, kind="session", force_day=False):
    """'Resets at 14:00 (3h54m)' or 'Resets Fri, 17:00 (3d 6h)'. kind: 'session' | 'week'."""
    loc = rst.astimezone()
    left = fmt_dur(rst - now)
    day = tr("d.days").split(",")[loc.weekday()]
    hm = loc.strftime("%H:%M")
    if kind == "week":
        return tr("u.reset_week", d=day, t=hm, left=left)
    if force_day or rst - now > timedelta(hours=20):
        return tr("u.reset_day", d=day, t=hm, left=left)
    return tr("u.reset_at", t=hm, left=left)


def color_for(pct):
    return BLUE if pct < 0.8 else AMBER if pct < 0.95 else RED


# ---------- dados locais ----------
def local_estimate(limit_tokens):
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=30)
    seen, evs = set(), []
    if not PROJ.exists():
        raise RuntimeError("sem ~/.claude/projects")
    for f in PROJ.rglob("*.jsonl"):
        try:
            if datetime.fromtimestamp(f.stat().st_mtime, timezone.utc) < since:
                continue
            with open(f, "r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    u = line.find('"usage"')
                    if u < 0:
                        continue
                    mt = RX_TS.search(line)
                    if not mt:
                        continue
                    try:
                        t = parse_ts(mt.group(1))
                    except ValueError:
                        continue
                    if t < since:
                        continue
                    mi, mr = RX_ID.search(line), RX_REQ.search(line)
                    if mi and mr:
                        k = mi.group(1) + ":" + mr.group(1)
                        if k in seen:
                            continue
                        seen.add(k)
                    tail = line[u:]
                    tok = num(RX_IN, tail) + num(RX_OUT, tail) + num(RX_CC, tail)
                    if tok <= 0:
                        continue
                    mm = RX_MODEL.search(line)
                    if mm and mm.group(1).startswith("<"):
                        continue
                    evs.append((t, tok))
        except OSError:
            continue
    evs.sort(key=lambda e: e[0])

    blocks, bs, total, opened, msgs = [], None, 0, False, 0
    for t, tok in evs:
        if not opened or t >= bs + WINDOW:
            if opened:
                blocks.append(total)
            bs = t.replace(minute=0, second=0, microsecond=0)
            total, opened, msgs = 0, True, 0
        total += tok
        msgs += 1
    active = opened and now < bs + WINDOW
    if opened and not active:
        blocks.append(total)
    mx = max(blocks + ([total] if active else []), default=0)
    week_ago = now - timedelta(days=7)
    return {
        "used": total if active else 0,
        "limit": limit_tokens if limit_tokens > 0 else max(mx, 1),
        "reset": bs + WINDOW if active else None,
        "active": active,
        "msgs": msgs if active else 0,
        "week": sum(tok for t, tok in evs if t >= week_ago),
    }


# ---------- API real ----------
def refresh_token(oauth):
    """Token expirado: renova com o refreshToken e grava de volta (atomico) em .credentials.json.
    O refreshToken roda a cada uso, entao o novo par PRECISA ser salvo. Retorna o oauth novo ou None."""
    rt = oauth.get("refreshToken")
    if not rt:
        return None
    body = json.dumps({"grant_type": "refresh_token", "refresh_token": rt,
                       "client_id": "9d1c250a-e61b-44d9-88ed-5944d1962f5e"}).encode()
    req = urllib.request.Request("https://console.anthropic.com/v1/oauth/token", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "PETAI/1.5"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            n = json.loads(r.read().decode("utf-8"))
        full = json.loads(CRED.read_text(encoding="utf-8"))
        o = full.get("claudeAiOauth", {})
        if o.get("refreshToken") != rt:  # outro processo (Claude Code) ja renovou: usa o dele
            return o if o.get("accessToken") else None
        o["accessToken"] = n["access_token"]
        o["refreshToken"] = n.get("refresh_token") or rt
        o["expiresAt"] = int((time.time() + int(n.get("expires_in", 28800))) * 1000)
        full["claudeAiOauth"] = o
        tmp = CRED.with_suffix(".tmp")
        tmp.write_text(json.dumps(full), encoding="utf-8")
        os.replace(tmp, CRED)
        return o
    except (urllib.error.URLError, OSError, ValueError, KeyError):
        return None


def fetch_api(retried=False):
    """Retorna (data|None, status, plano)."""
    if not CRED.exists():
        return None, tr("api.nocred"), ""
    try:
        oauth = json.loads(CRED.read_text(encoding="utf-8")).get("claudeAiOauth", {})
    except (OSError, ValueError):
        return None, tr("api.badcred"), ""
    plan = str(oauth.get("subscriptionType") or "")
    token = oauth.get("accessToken")
    if not token:
        return None, tr("api.notoken"), plan
    exp = oauth.get("expiresAt")
    if exp and time.time() * 1000 >= exp - 60000:
        oauth = refresh_token(oauth)
        if not oauth:
            return None, tr("api.expired"), plan
        token = oauth["accessToken"]
    req = urllib.request.Request(
        "https://api.anthropic.com/api/oauth/usage",
        headers={
            "Authorization": "Bearer " + token,
            "anthropic-beta": "oauth-2025-04-20",
            "User-Agent": "PETAI/1.5",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401 and not retried and refresh_token(oauth):
            return fetch_api(True)
        return None, "API %d" % e.code, plan
    except (urllib.error.URLError, OSError):
        return None, tr("api.nonet"), plan
    except ValueError:
        return None, tr("api.unexpected"), plan
    if not isinstance(data, dict) or (data.get("five_hour") or {}).get("utilization") is None:
        return None, tr("api.unexpected"), plan
    return data, "", plan


def window_of(data, key):
    """(pct 0-100, reset_utc|None) de uma janela da API, ou None."""
    w = (data or {}).get(key)
    if not isinstance(w, dict) or w.get("utilization") is None:
        return None
    try:
        reset = round_min(parse_ts(w["resets_at"])) if w.get("resets_at") else None
        if reset and reset < datetime.now(timezone.utc):  # janela ja renovou: o valor guardado e velho -> 0%, sem sessao ativa
            return 0.0, None
        return float(w["utilization"]), reset
    except (ValueError, TypeError):
        return None


# ---------- app ----------
class App:
    def __init__(self):
        self.cfg = {"limit": 0, "x": None, "y": None, "topmost": True, "expanded": True,
                    "week_limit": 1900000}
        try:
            self.cfg.update(json.loads(CFG.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        self.root = tk.Tk()
        r = self.root
        r.overrideredirect(True)
        r.attributes("-topmost", bool(self.cfg["topmost"]))
        r.attributes("-alpha", 0.97)
        r.configure(bg=BG)
        self.sw, self.sh = r.winfo_screenwidth(), r.winfo_screenheight()
        try:  # area virtual (varios monitores)
            import ctypes
            gm = ctypes.windll.user32.GetSystemMetrics
            self.vx, self.vy, self.vw, self.vh = gm(76), gm(77), gm(78), gm(79)
            if self.vw <= 0 or self.vh <= 0:
                raise ValueError
        except Exception:  # noqa: BLE001
            self.vx, self.vy, self.vw, self.vh = 0, 0, self.sw, self.sh
        x = self.cfg["x"] if self.cfg["x"] is not None else self.sw - W - 12
        y = self.cfg["y"] if self.cfg["y"] is not None else self.sh - H_COMPACT - 60
        if not (self.vx <= x < self.vx + self.vw - 40 and self.vy <= y < self.vy + self.vh - 40):
            x, y = self.sw - W - 12, self.sh - H_COMPACT - 60
        self.height = H_COMPACT
        r.geometry("%dx%d+%d+%d" % (W, self.height, x, y))
        self.c = tk.Canvas(r, width=W, height=self.height, bg=BG, highlightthickness=1,
                           highlightbackground=LINE)
        self.c.pack(fill="both", expand=True)

        self.data, self.status, self.plan = None, tr("u.waiting"), ""
        self.api_time = None
        self.local = None
        self.err = ""
        self.last_api = 0.0
        self.busy = False
        self.dx = self.dy = 0

        self.menu = tk.Menu(r, tearoff=0)
        self.menu.add_command(label=tr("bar.refresh"), command=lambda: self.refresh(force=True))
        self.menu.add_command(label=tr("bar.toggle"), command=self.toggle_expand)
        self.menu.add_command(label=tr("bar.calibrate"), command=self.calibrate)
        self.menu.add_command(label=tr("bar.setlimit"), command=self.ask_limit)
        self.menu.add_command(label=tr("bar.autolimit"), command=self.auto_limit)
        self.top_var = tk.BooleanVar(value=bool(self.cfg["topmost"]))
        self.menu.add_checkbutton(label=tr("m.topmost"), variable=self.top_var, command=self.toggle_top)
        self.menu.add_separator()
        self.menu.add_command(label=tr("bar.quit"), command=self.quit)

        self.c.bind("<ButtonPress-1>", self.on_down)
        self.c.bind("<B1-Motion>", self.on_drag)
        self.c.bind("<ButtonRelease-1>", lambda e: self.save())
        self.c.bind("<Double-Button-1>", lambda e: self.toggle_expand())
        self.c.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))

        self.refresh(force=True)
        self.tick()
        self.tick_draw()

    # ---- interacao ----
    def on_down(self, e):
        self.dx, self.dy = e.x, e.y

    def on_drag(self, e):
        self.root.geometry("+%d+%d" % (self.root.winfo_x() + e.x - self.dx,
                                       self.root.winfo_y() + e.y - self.dy))

    def toggle_top(self):
        self.cfg["topmost"] = self.top_var.get()
        self.root.attributes("-topmost", self.cfg["topmost"])
        self.save()

    def toggle_expand(self):
        self.cfg["expanded"] = not self.cfg["expanded"]
        self.save()
        self.draw()

    def ask_limit(self):
        v = simpledialog.askinteger(tr("bar.limit_title"), tr("bar.limit_ask"),
                                    parent=self.root, minvalue=0, initialvalue=self.cfg["limit"])
        if v is not None:
            self.cfg["limit"] = v
            self.save()
            self.refresh(force=True)

    def calibrate(self):
        """Ajusta limites locais a partir dos % mostrados na pagina de uso do Claude."""
        L = self.local
        if not L:
            return
        p5 = simpledialog.askfloat(tr("cal.title"), tr("cal.p5"),
                                   parent=self.root, minvalue=0, maxvalue=100)
        p7 = simpledialog.askfloat(tr("cal.title"), tr("cal.p7"),
                                   parent=self.root, minvalue=0, maxvalue=100)
        if p5 and L["used"] > 0:
            self.cfg["limit"] = int(L["used"] / (p5 / 100.0))
        if p7 and L["week"] > 0:
            self.cfg["week_limit"] = int(L["week"] / (p7 / 100.0))
        self.save()
        self.refresh(force=True)

    def auto_limit(self):
        self.cfg["limit"] = 0
        self.save()
        self.refresh(force=True)

    def save(self):
        self.cfg["x"], self.cfg["y"] = self.root.winfo_x(), self.root.winfo_y()
        try:
            CFG_DIR.mkdir(parents=True, exist_ok=True)
            CFG.write_text(json.dumps(self.cfg), encoding="utf-8")
        except OSError:
            pass

    def quit(self):
        self.save()
        self.root.destroy()

    # ---- dados ----
    def refresh(self, force=False):
        if self.busy:
            return
        self.busy = True
        threading.Thread(target=self.work, args=(force,), daemon=True).start()

    def work(self, force):
        try:
            self.local = local_estimate(int(self.cfg["limit"]))
            self.err = ""
        except Exception as ex:  # noqa: BLE001
            self.err = str(ex)
        if force or time.time() - self.last_api >= 60:
            self.last_api = time.time()
            try:
                self.data, self.status, self.plan = fetch_api()
                if self.data:
                    self.api_time = datetime.now()
            except Exception as ex:  # noqa: BLE001
                self.data, self.status = None, str(ex)
        self.busy = False
        try:
            self.root.after(0, self.draw)
        except (tk.TclError, RuntimeError):
            pass

    def tick(self):
        self.refresh()
        self.root.after(30000, self.tick)

    def tick_draw(self):  # mantem contagem regressiva viva
        self.draw()
        self.root.after(15000, self.tick_draw)

    # ---- modelo de exibicao ----
    def session_row(self, now):
        """dict: label, sub, pct(0-1|None), right, real"""
        w = window_of(self.data, "five_hour")
        if w:
            pct, rst = w[0] / 100.0, w[1]
            act = bool(rst and rst > now)
            sub = reset_text(rst, now, "session") if act else tr("u.no_active")
            return dict(label=tr("u.session"), sub=sub, pct=pct, right=tr("u.used", w[0]), real=True)
        L = self.local
        if L:
            pct = min(L["used"] / L["limit"], 1.0)
            sub = reset_text(L["reset"], now, "session") if L["active"] and L["reset"] else tr("u.no_active")
            return dict(label=tr("u.session"), sub=sub, pct=pct,
                        right=tr("u.used_est", pct * 100), real=False)
        return dict(label=tr("u.session"), sub=self.err or tr("u.loading"), pct=0.0, right="--", real=False)

    def weekly_rows(self, now):
        rows = []
        specs = (("seven_day", tr("u.all_models")), ("seven_day_sonnet", tr("u.sonnet_only")),
                 ("seven_day_opus", tr("u.opus_only")), ("seven_day_oauth_apps", tr("u.apps")))
        for key, label in specs:
            w = window_of(self.data, key)
            if not w:
                continue
            sub = reset_text(w[1], now, "week", force_day=True) if w[1] else ""
            rows.append(dict(label=label, sub=sub, pct=w[0] / 100.0, right=tr("u.used", w[0]), real=True))
        if not rows:
            wk = self.local["week"] if self.local else 0
            lim = max(int(self.cfg.get("week_limit") or 0), 1)
            pct = min(wk / lim, 1.0)
            rows.append(dict(label=tr("u.all_models"), sub=tr("u.est_week", fmt_tok(wk)),
                             pct=pct, right=tr("u.used_est", pct * 100), real=False))
        return rows

    def footer(self, now, sess):
        lines = []
        L = self.local
        w = window_of(self.data, "five_hour")
        if w and w[1] and w[1] > now:
            el = (WINDOW - (w[1] - now)).total_seconds() / 3600.0
            p = w[0] / 100.0
            if el > 0.08 and p > 0:
                rate = p / el
                rem_h = (w[1] - now).total_seconds() / 3600.0
                h100 = (1 - p) / rate
                if h100 < rem_h:
                    lines.append(tr("u.proj_full", fmt_dur(timedelta(hours=h100))))
                else:
                    lines.append(tr("u.proj_pct", min(p + rate * rem_h, 9.99) * 100))
        if L and L["active"]:
            lines.append(tr("u.local_session", tok=fmt_tok(L["used"]), n=L["msgs"]))
        if sess["real"]:
            src = "API" + (" · %s" % self.api_time.strftime("%H:%M:%S") if self.api_time else "")
        else:
            src = tr("u.src_est", self.status or tr("u.waiting"))
        if self.plan:
            src += tr("u.plan", self.plan)
        lines.append(src)
        return lines

    # ---- desenho ----
    def bar(self, x0, x1, y, pct):
        c = self.c
        c.create_rectangle(x0, y, x1, y + 8, fill=TRACK, width=0)
        if pct:
            c.create_rectangle(x0, y, x0 + int((x1 - x0) * min(pct, 1.0)), y + 8,
                               fill=color_for(pct), width=0)

    def full_row(self, y, row):
        c = self.c
        c.create_text(10, y + 6, text=row["label"], anchor="nw", fill=FG, font=(FONT, 10))
        c.create_text(10, y + 26, text=row["sub"], anchor="nw", fill=FG2, font=(FONT, 9))
        bx0, bx1 = 228, W - 92
        if row["pct"] is not None:
            self.bar(bx0, bx1, y + 19, row["pct"])
        c.create_text(W - 12, y + 14, text=row["right"], anchor="ne", fill=FG2, font=(FONT, 10))

    def draw(self):
        c = self.c
        c.delete("all")
        now = datetime.now(timezone.utc)
        sess = self.session_row(now)
        weeks = self.weekly_rows(now)
        worst = max([sess["pct"] or 0] + [r["pct"] or 0 for r in weeks])

        if self.cfg["expanded"]:
            y = 4
            self.full_row(y, sess)
            y += ROW_H + 6
            c.create_text(10, y, text="Limites semanais", anchor="nw", fill=FG, font=(FONT, 10, "bold"))
            y += 26
            for row in weeks:
                self.full_row(y, row)
                y += ROW_H
            c.create_line(10, y + 2, W - 10, y + 2, fill=LINE)
            y += 8
            for ln in self.footer(now, sess):
                c.create_text(10, y, text=ln, anchor="nw", fill=FG2, font=(FONT, 8))
                y += 15
            total_h = y + 6
        else:
            for yy, row in ((4, sess), (33, weeks[0])):
                c.create_text(8, yy, text="%s  %s" % ("5h" if yy == 4 else "7d", row["right"].replace(" usado", "")),
                              anchor="nw", fill=FG, font=(FONT, 9, "bold"))
                c.create_text(W - 8, yy, text=row["sub"], anchor="ne", fill=FG2, font=(FONT, 9))
                if row["pct"] is not None:
                    self.bar(8, W - 8, yy + 17, row["pct"])
            total_h = H_COMPACT
        c.configure(highlightbackground=RED if worst >= 0.9 else LINE)
        self.resize(total_h)
        self.root.title("PETAI - " + ("API" if sess["real"] else "local (%s)" % (self.status or tr("u.waiting"))))

    def resize(self, new_h):
        if new_h == self.height:
            return
        r = self.root
        r.update_idletasks()
        y = r.winfo_y()
        if y + self.height / 2 > self.vy + self.vh / 2:  # metade inferior: cresce para cima
            y -= new_h - self.height
        y = max(self.vy, min(y, self.vy + self.vh - new_h))
        self.height = new_h
        self.c.configure(height=new_h)
        r.geometry("%dx%d+%d+%d" % (W, new_h, r.winfo_x(), y))


if __name__ == "__main__":
    i18n.set_lang(i18n.detect())
    App().root.mainloop()
