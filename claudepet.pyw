"""PETAI: mascote do Claude + painel de uso, sempre no topo. Somente biblioteca padrao.

Arte e animacoes: pet-assets/*.svg (projeto claude-desktop-pet, Harriszed; ver pet-assets/NOTICE.md:
a arte NAO esta sob a licenca MIT e o personagem pertence a Anthropic. Uso pessoal local apenas).
O mascote reage ao que o Claude Code faz lendo os transcripts em ~/.claude/projects (sem hooks).
Uso (5h / 7d): API de uso (token do ~/.claude) com fallback para estimativa local (marcada com ~).
"""
import json
import math
import os
import random
import re
import sqlite3
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tkinter import simpledialog

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import claudebar as cb  # noqa: E402  (reaproveita fetch_api/local_estimate/window_of)
import coins  # noqa: E402  (token-coins, pilha de moedas e loja de itens)
import scenery  # noqa: E402  (ambiente do cenario: rural/cidade/capital, com ou sem mar)
import i18n  # noqa: E402  (textos traduzidos: ingles por padrao)
from i18n import t as tr  # noqa: E402
import minipill  # noqa: E402  (mini pilula: so mascote + 5h/W)
import tray  # noqa: E402  (icone na bandeja do Windows, so ctypes)
import updater  # noqa: E402  (atualizacao automatica a partir do repositorio)

ASSETS = HERE / "pet-assets"
PROJ = cb.PROJ
CFG_DIR = cb.CFG_DIR
CFG = CFG_DIR / "claudepet.json"
WIDGET_SNAPSHOT = CFG_DIR / "windows-widget.json"

# ---------- layout (espelha o card do projeto original) ----------
CARD_W = 340
PAD = 10
SCENE_X, SCENE_Y, SCENE_W, SCENE_H = 11, 33, 318, 106
LANE_W, VIEW_TOP, VIEW_H, GROUND_Y = 600, 20, 200, 196
K = SCENE_W / LANE_W
SY = SCENE_H / VIEW_H
STATUS_Y = SCENE_Y + SCENE_H + 8
BASE_H = STATUS_Y + 28
CHAR_W, CHAR_H, CHAR_TOP = 128, 117.3, -10.6
CENTER_X, MIN_X, MAX_X = 180, 120, 240
WALK_SPEED = 90
WANDER_MS = 15000

BAR_H = 60
BLOCK_W = 230
CARD_W_MIN, CARD_W_MAX = 230, 760  # limites de largura do cartao
MINI_W = 86      # largura de cada bloco de uso no modo barra mini (escala < 0.8)
BAR_U_MIN = 0.5  # menor escala vertical da barra (1.0 = tamanho original)
USAGE_POLL = 300  # s entre consultas a API de uso (ela devolve 429 se for consultada com mais frequencia)
ORANGE = "#d97757"
FG, FG2, FG3 = "#e8e2da", "#b9b2a8", "#8d867c"
TRACK = "#3a3530"
BLUE_TRACK = "#3a3530"

# ---------- Codex (linha extra embaixo da do Claude, so aparece se o Codex estiver instalado) ----------
CODEX_DIR = Path(os.environ.get("CODEX_HOME") or (cb.HOME / ".codex"))
CODEX_SESS = CODEX_DIR / "sessions"
CX_BLUE, CX_HI, CX_TRACK = "#3b9cff", "#cfe4ff", "#1b2a3a"
CX_H_BAR, CX_H_CARD = 54, 30
GRIP = 8  # largura (px) da alca de redimensionar na borda direita da barra
# o parceiro do Codex e o mesmo mascote, so que preto com olhos azuis (corpo laranja -> preto, "tinta" preta -> azul)
CX_RECOLOR = {"#DD775B": "#0c0c10", "#000000": "#35a2ff"}
BD_IDLE = ("idle", "idle-look-around", "idle-breathe")


def claude_logged_in():
    """Claude Code logado = ~/.claude/.credentials.json com accessToken (so checa se existe; nao guarda nem mostra)."""
    try:
        return bool(json.loads(cb.CRED.read_text(encoding="utf-8")).get("claudeAiOauth", {}).get("accessToken"))
    except (OSError, ValueError, AttributeError):
        return False


def codex_logged_in():
    """Codex logado = ~/.codex/auth.json com tokens (ou chave de API)."""
    try:
        d = json.loads((CODEX_DIR / "auth.json").read_text(encoding="utf-8"))
        return bool(d.get("tokens") or d.get("OPENAI_API_KEY"))
    except (OSError, ValueError, AttributeError):
        return False


def cx_recent_files(root, days=3, top=4):
    """Rollouts mais recentes (por mtime) em sessions/AAAA/MM/DD. Le so as ultimas pastas de dia."""
    found, seen = [], 0
    try:
        for y in sorted((p for p in root.iterdir() if p.is_dir()), reverse=True):
            for m in sorted((p for p in y.iterdir() if p.is_dir()), reverse=True):
                for d in sorted((p for p in m.iterdir() if p.is_dir()), reverse=True):
                    fs = list(d.glob("rollout-*.jsonl"))
                    if fs:
                        found += fs
                        seen += 1
                    if seen >= days:
                        raise StopIteration
    except StopIteration:
        pass
    except OSError:
        pass
    out = []
    for f in found:
        try:
            out.append((f.stat().st_mtime, f))
        except OSError:
            continue
    out.sort(key=lambda t: t[0], reverse=True)
    return out[:top]


def cx_db_activity():
    """Codex novo grava a atividade em ~/.codex/state_N.sqlite (threads.updated_at), nao mais nos rollouts. Epoch ou None."""
    try:
        dbs = sorted(CODEX_DIR.glob("state_*.sqlite"), key=lambda p: p.name, reverse=True)
        if not dbs:
            return None
        con = sqlite3.connect("file:%s?mode=ro" % dbs[0].as_posix(), uri=True, timeout=1)
        try:
            row = con.execute("select max(updated_at) from threads").fetchone()
        finally:
            con.close()
        v = float(row[0]) if row and row[0] else None
        return v / 1000.0 if v and v > 1e11 else v  # segundos (ou ms)
    except Exception:
        return None


def cx_turn_activity(now):
    """Turn notifications from the running app server, without reading message content."""
    try:
        dbs = sorted(CODEX_DIR.glob("logs_*.sqlite"), key=lambda p: p.name, reverse=True)
        if not dbs:
            return None, 0
        con = sqlite3.connect(dbs[0].resolve().as_uri() + "?mode=ro", uri=True, timeout=0.25)
        try:
            rows = con.execute("""
                SELECT ts, process_uuid, feedback_log_body GLOB 'app-server event: turn/started *'
                FROM logs
                WHERE ts >= ? AND target = 'codex_app_server::outgoing_message'
                  AND (feedback_log_body GLOB 'app-server event: turn/started *'
                       OR feedback_log_body GLOB 'app-server event: turn/completed *')
                ORDER BY ts, ts_nanos, id
            """, (int(now) - 1800,)).fetchall()
        finally:
            con.close()
    except (OSError, sqlite3.Error, ValueError):
        return None, 0

    pending = {}
    for _, process, started in rows:
        pending[process] = max(0, pending.get(process, 0) + (1 if started else -1))
    if any(pending.values()):
        return "working", rows[-1][0]
    return ("done", rows[-1][0]) if rows else (None, 0)


def cx_read():
    """Ultimo limite do Codex gravado nos rollouts (evento token_count -> rate_limits). Retorna dict ou None."""
    if not codex_logged_in():
        return None
    files = cx_recent_files(CODEX_SESS) if CODEX_SESS.exists() else []
    mt = files[0][0] if files else None
    db = cx_db_activity()
    if db and (not mt or db > mt):
        mt = db
    now = time.time()
    state, state_at = cx_turn_activity(now)
    res = {"p": None, "s": None, "mtime": mt, "state": state, "state_at": state_at}
    for index, (file_time, f) in enumerate(files):
        try:
            with open(f, "rb") as fh:
                fh.seek(0, 2)
                size = fh.tell()
                fh.seek(max(0, size - 262144))
                lines = fh.read().decode("utf-8", "ignore").splitlines()
        except OSError:
            continue
        if index == 0 and state != "working" and now - file_time < 300 and file_time > state_at:
            states = {"task_started": "working", "task_complete": "done", "turn_aborted": "idle"}
            for ln in reversed(lines):
                if not any(name in ln for name in states):
                    continue
                try:
                    event = json.loads(ln)
                except ValueError:
                    continue
                if event.get("type") == "event_msg":
                    state = states.get((event.get("payload") or {}).get("type"))
                    if state:
                        try:
                            event_time = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00")).timestamp()
                        except (KeyError, TypeError, ValueError, AttributeError):
                            event_time = file_time
                        if event_time > state_at and now - event_time < 300:
                            res.update(state=state, state_at=event_time)
                        break
        for ln in reversed(lines):
            if '"rate_limits"' not in ln:
                continue
            try:
                rl = (json.loads(ln).get("payload") or {}).get("rate_limits")
            except ValueError:
                continue
            if not isinstance(rl, dict) or not isinstance(rl.get("primary"), dict):
                continue
            if rl.get("limit_id") not in (None, "codex"):
                continue
            for key, name in (("p", "primary"), ("s", "secondary")):
                w = rl.get(name)
                if isinstance(w, dict) and w.get("used_percent") is not None:
                    res[key] = {"pct": float(w["used_percent"]), "resets": w.get("resets_at"),
                                "minutes": int(w.get("window_minutes") or 0)}
            return res
    return res

def state_label(s):
    """Texto do estado (traduzido); vazio se o estado nao tem rotulo."""
    k = "st." + str(s)
    v = tr(k)
    return "" if v == k else v


IDLE_VARIANTS = {"idle": 2, "idle-look-around": 3, "idle-breathe": 3}


SHOW_FLAG = CFG_DIR / "show.flag"
UPDATED_FLAG = CFG_DIR / "updated.flag"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "PETAI"
RUN_OLD = "ClaudePet"  # nome antigo da entrada de inicializacao (migrada)


def autostart_enabled():
    """True se inicia com o Windows. Migra a entrada antiga 'ClaudePet' para 'PETAI' (mesmo comando, so o nome muda)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            try:
                winreg.QueryValueEx(k, RUN_NAME)
                return True
            except OSError:
                pass
            try:
                val, typ = winreg.QueryValueEx(k, RUN_OLD)
            except OSError:
                return False
            winreg.SetValueEx(k, RUN_NAME, 0, typ, val)
            winreg.DeleteValue(k, RUN_OLD)
            return True
    except OSError:
        return False


def set_autostart(on):
    """Liga/desliga a inicializacao com o Windows (HKCU, so para este usuario). Acionado pelo usuario no menu."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            try:
                winreg.DeleteValue(k, RUN_OLD)
            except OSError:
                pass
            if on:
                exe = Path(sys.executable)
                if exe.name.lower() == "python.exe":
                    exe = exe.with_name("pythonw.exe")
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, '"%s" "%s"' % (exe, Path(__file__).resolve()))
            else:
                try:
                    winreg.DeleteValue(k, RUN_NAME)
                except OSError:
                    pass
    except OSError:
        pass


# ---------- cores ----------
def hexrgb(c):
    return [int(c[i:i + 2], 16) for i in (1, 3, 5)]


def mix(a, b, t):
    ra, rb = hexrgb(a), hexrgb(b)
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(x + (y - x) * t))) for x, y in zip(ra, rb))


def blend(a, b, t):
    if isinstance(a, list):
        return [mix(x, y, t) for x, y in zip(a, b)]
    if isinstance(a, str):
        return mix(a, b, t)
    return a + (b - a) * t


PALETTES = {
    "night": dict(sky=["#171a2c", "#1b1f35", "#20253f", "#262c4a"], hill=["#2c3150", "#2a2f4c"], grass=["#6b8f4e", "#557540"], tuft="#7da35b", stars=1, cloud=0, cloudc="#3a4166"),
    "dawn": dict(sky=["#3b3a63", "#7a5a82", "#d9808a", "#f4b27a"], hill=["#5c4068", "#563b62"], grass=["#6f8f55", "#587545"], tuft="#86a863", stars=0.3, cloud=0.5, cloudc="#ffd3c4"),
    "day": dict(sky=["#4a90d9", "#6aa8e4", "#8cc0ee", "#b0d6f4"], hill=["#5f8a78", "#58826f"], grass=["#6fae4e", "#5a9340"], tuft="#8cc462", stars=0, cloud=1, cloudc="#ffffff"),
    "sunset": dict(sky=["#2f2b5a", "#8a4a7a", "#e0705a", "#f5a55a"], hill=["#53325a", "#4d2d54"], grass=["#6b8648", "#557040"], tuft="#80a05a", stars=0.2, cloud=0.5, cloudc="#ffc29a"),
}
TIMELINE = [(0, "night"), (5, "night"), (6.5, "dawn"), (8.5, "day"), (17, "day"), (18.5, "sunset"), (20.5, "night"), (24, "night")]
STARS = [(30, 40), (96, 64), (150, 34), (222, 52), (276, 30), (330, 70), (392, 44), (462, 62), (522, 36), (570, 78), (60, 96), (186, 104), (300, 112), (420, 100), (540, 118)]
CLOUDS = [(60, 52, 1), (318, 40, 0.8), (452, 80, 0.9), (180, 34, 0.7), (560, 46, 0.8), (230, 86, 0.6), (8, 92, 0.7), (390, 98, 0.6), (510, 22, 0.7)]
TREES = [(34, 1), (58, 0.8), (150, 1.1), (290, 0.9), (318, 1.2), (436, 1), (532, 1.1), (566, 0.8)]


def palette_at(h):
    k = 0
    while k < len(TIMELINE) - 2 and h >= TIMELINE[k + 1][0]:
        k += 1
    (h0, n0), (h1, n1) = TIMELINE[k], TIMELINE[k + 1]
    t = (h - h0) / (h1 - h0)
    A, B = PALETTES[n0], PALETTES[n1]
    return {key: blend(A[key], B[key], t) for key in A}


# ---------- clima ----------
WX = {
    "clear": {}, "partly": {"clouds": 4},
    "cloudy": {"tint": "#7b8494", "amt": 0.35, "clouds": 7, "sun": 0.35},
    "fog": {"tint": "#a9b3bd", "amt": 0.45, "clouds": 3, "sun": 0.3},
    "rain": {"tint": "#5d6677", "amt": 0.5, "clouds": 8, "sun": 0.12},
    "storm": {"tint": "#3e4456", "amt": 0.62, "clouds": 9, "sun": 0.05},
    "snow": {"tint": "#aab4c4", "amt": 0.4, "clouds": 7, "sun": 0.2},
}
WX_CHOICES = [("wx.live", None), ("wx.clear", "clear"), ("wx.partly", "partly"), ("wx.cloudy", "cloudy"),
              ("wx.fog", "fog"), ("wx.rain", "rain"), ("wx.snow", "snow"), ("wx.storm", "storm")]
WORKING = {"thinking", "using-tool", "directing-helpers", "reading", "writing", "running-commands", "searching-web",
           "searching-code", "testing", "committing", "compacting", "context-nearly-full", "plan-progress", "server-running"}


def moon_phase(dt):
    """Fase da lua: 0 = nova, 0.5 = cheia (mes sinodico a partir da lua nova de 2000-01-06 18:14 UTC)."""
    ref = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)
    days = (dt - ref).total_seconds() / 86400.0
    return (days % 29.530588853) / 29.530588853


def wx_kind(code):
    if code == 0:
        return "clear"
    if code <= 2:
        return "partly"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if 51 <= code <= 67 or 80 <= code <= 82:
        return "rain"
    if 71 <= code <= 77 or code in (85, 86):
        return "snow"
    return "storm" if code >= 95 else "clear"


def _get_json(url):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "PETAI/1.5"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_weather(cfg):
    """Retorna (tipo_de_clima, loc). Privacidade: so sai o IP publico (para ipwho.is, se nao houver local manual)
    e latitude/longitude arredondadas a 0,1 grau (~11 km) para open-meteo.com. Nada mais."""
    loc = cfg.get("weather_loc")
    if not loc:
        loc = cfg.get("loc")
        if not loc or time.time() - loc.get("at", 0) > 86400:
            g = _get_json("https://ipwho.is/")
            if g.get("success") is False:
                return None, None
            loc = {"lat": round(float(g["latitude"]), 1), "lon": round(float(g["longitude"]), 1), "at": time.time()}
    lat, lon = round(float(loc["lat"]), 1), round(float(loc["lon"]), 1)
    w = _get_json("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&current=weather_code,precipitation,cloud_cover" % (lat, lon))
    cur = w.get("current") or {}
    if isinstance(cur.get("weather_code"), (int, float)):
        return wx_kind_real(int(cur["weather_code"]), cur.get("precipitation"), cur.get("cloud_cover")), loc
    return None, loc


def wx_kind_real(code, precip=None, cloud=None):
    """Clima realista: so mostra chuva/neve se estiver precipitando de verdade (o codigo 'garoa' do modelo vem com
    0,03 mm e nublado; o buscador mostra 'parcialmente ensolarado'). Ceu limpo/parcial/nublado vem da cobertura de nuvens."""
    kind = wx_kind(code)
    try:
        wet = float(precip) >= 0.2 if precip is not None else True
    except (TypeError, ValueError):
        wet = True
    if kind in ("rain", "snow") and not wet:
        kind = "partly"  # garoa fraca/sem chuva medida: cai para o ceu
    if kind in ("clear", "partly", "cloudy") and isinstance(cloud, (int, float)):
        kind = "clear" if cloud < 25 else ("partly" if cloud < 85 else "cloudy")
    return kind


# ---------- sprites SVG (retangulos + frames alternados por opacidade) ----------
RX_G = re.compile(r'<g class="cm-frame cm-frame-(\d+)">(.*?)</g>', re.S)
RX_RECT = re.compile(r'<rect x="(-?[\d.]+)" y="(-?[\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="([^"]+)"')
RX_HEX = re.compile(r"#[0-9A-Fa-f]{6}|#[0-9A-Fa-f]{3}")
RX_KF = re.compile(r"@keyframes (\S+) \{((?:[^{}]|\{[^{}]*\})*)\}")
RX_STEP = re.compile(r"([\d.]+)% \{ opacity: ([\d.]+); \}")


class Sprite:
    def __init__(self, path, recolor=None):
        txt = path.read_text(encoding="utf-8")
        vb = re.search(r'viewBox="(-?[\d.]+) (-?[\d.]+) ([\d.]+) ([\d.]+)"', txt)
        self.vx, self.vy, self.vw, self.vh = (float(g) for g in vb.groups())
        self.frames = {}
        for m in RX_G.finditer(txt):
            rects = []
            for r in RX_RECT.finditer(m.group(2)):
                col = RX_HEX.search(r.group(5))
                if col:
                    c = col.group(0)
                    if len(c) == 4:
                        c = "#" + "".join(ch * 2 for ch in c[1:])
                    if recolor:
                        c = recolor.get(c.upper(), c)
                    rects.append((float(r.group(1)), float(r.group(2)), float(r.group(3)), float(r.group(4)), c))
            self.frames[int(m.group(1))] = rects
        d = re.search(r"calc\(([\d.]+)s", txt)
        self.duration = float(d.group(1)) if d else 4.0
        kf = {}
        for m in RX_KF.finditer(txt):
            n = re.search(r"-(\d+)$", m.group(1))
            if n:
                kf[int(n.group(1))] = [(float(p), float(o)) for p, o in RX_STEP.findall(m.group(2))]
        bps = sorted({p for steps in kf.values() for p, _ in steps} | {0.0})
        timeline = []
        for bp in bps:
            vis = set()
            for n in self.frames:
                steps = kf.get(n)
                if not steps:
                    if n == min(self.frames):
                        vis.add(n)
                    continue
                op = steps[0][1]
                for p, o in steps:
                    if p <= bp + 1e-9:
                        op = o
                if op > 0.5:
                    vis.add(n)
            if not timeline or timeline[-1][1] != vis:
                timeline.append((bp, vis))
        self.timeline = timeline  # [(pct, set(frames))]


# ---------- leitura dos transcripts do Claude Code ----------
def tool_state(name, inp):
    cmd = str((inp or {}).get("command", ""))
    if name == "Read":
        return "reading"
    if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        return "writing"
    if name in ("Grep", "Glob"):
        return "searching-code"
    if name in ("WebSearch", "WebFetch"):
        return "searching-web"
    if name == "TodoWrite":
        return "plan-progress"
    if name in ("Task", "Agent"):
        return "directing-helpers"
    if name == "AskUserQuestion":
        return "waiting-for-you"
    if name in ("Bash", "PowerShell"):
        if re.search(r"\bgit\s+(commit|push)\b", cmd):
            return "committing"
        if re.search(r"\b(test|jest|vitest|pytest|playwright|mocha)\b", cmd):
            return "testing"
        if re.search(r"\b(run dev|npm start|expo start|vite|http-server|serve)\b", cmd):
            return "server-running"
        return "running-commands"
    return "using-tool"


def action_text(name, inp):
    inp = inp or {}
    base = lambda p: os.path.basename(str(p).replace("\\", "/")) or str(p)
    if name == "Read":
        return tr("act.read", base(inp.get("file_path", "")))
    if name in ("Edit", "MultiEdit", "NotebookEdit"):
        return tr("act.edit", base(inp.get("file_path", inp.get("notebook_path", ""))))
    if name == "Write":
        return tr("act.write", base(inp.get("file_path", "")))
    if name in ("Bash", "PowerShell"):
        return str(inp.get("command", "")).strip().split("\n")[0][:70]
    if name in ("Grep", "Glob"):
        return tr("act.grep", str(inp.get("pattern", ""))[:50])
    if name == "WebSearch":
        return tr("act.websearch", str(inp.get("query", ""))[:50])
    if name == "WebFetch":
        m = re.search(r"//([^/]+)", str(inp.get("url", "")))
        return tr("act.fetch", m.group(1) if m else tr("act.fetch_page"))
    if name in ("Task", "Agent"):
        return tr("act.task", str(inp.get("description", ""))[:50])
    if name == "TodoWrite":
        return tr("act.plan")
    if name == "AskUserQuestion":
        return tr("act.ask")
    return name[:40]


class MiniSprite:
    """Sprite SVG animado independente (usado pelos ajudantes). Mesmo esquema de frames do mascote principal."""

    def __init__(self, app, spr, tag):
        self.app, self.spr, self.tag = app, spr, tag
        self.job, self.idx, self.shown, self.alive = None, 0, set(), True

    def build(self, ox, oy, width, layer="helper", flip=False):
        c = self.app.c
        s = width / self.spr.vw
        for n, rects in self.spr.frames.items():
            for (x, y, w, h, col) in rects:
                a, b = x - self.spr.vx, y - self.spr.vy
                if flip:
                    a = self.spr.vw - a - w
                x0, x1 = round(ox + a * s), round(ox + (a + w) * s)
                y0, y1 = round(oy + b * s), round(oy + (b + h) * s)
                ap = self.app  # nada desenhado fora da cena (Zzz, chapeu, bracos levantados)
                x0, x1 = max(x0, ap.sx), min(max(x1, x0 + 1), ap.sx + ap.scw)
                y0, y1 = max(y0, ap.sy_), min(max(y1, y0 + 1), ap.sy_ + ap.sch)
                if x1 <= x0 or y1 <= y0:
                    continue
                c.create_rectangle(x0, y0, x1, y1, fill=col, width=0, state="hidden",
                                   tags=(layer, self.tag, "%sf%d" % (self.tag, n)))
        self.step()

    def step(self):
        if not self.alive:
            return
        tl = self.spr.timeline
        i = self.idx % len(tl)
        pct, vis = tl[i]
        c = self.app.c
        for n in self.shown - vis:
            c.itemconfigure("%sf%d" % (self.tag, n), state="hidden")
        for n in vis - self.shown:
            c.itemconfigure("%sf%d" % (self.tag, n), state="normal")
        self.shown = set(vis)
        nxt = tl[i + 1][0] if i + 1 < len(tl) else 100.0
        self.idx = i + 1
        self.job = self.app.root.after(max(30, int((nxt - pct) / 100.0 * self.spr.duration * 1000)), self.step)

    def stop(self):
        self.alive = False
        if self.job:
            try:
                self.app.root.after_cancel(self.job)
            except tk.TclError:
                pass
        self.app.c.delete(self.tag)


# --- adereços das animações extras (pixel art: cada letra e uma cor; "." = vazio) ---
PIZZA = ["CCCCCCC", "CYYPYYC", ".YPYYY.", "..YYPY.", "...YY..", "....Y.."]
PAL_PIZZA = {"C": "#d9a441", "Y": "#f2c14e", "P": "#c2453f"}
DUCK = ["...YYY...", "..YYYYY..", "..YKYYOO.", "..YYYYY..", ".YYYYYYY.", "YYYYYYYYY", "YYYYYYYY.", ".YYYYYY.."]
PAL_DUCK = {"Y": "#ffd84a", "K": "#1b1b1b", "O": "#ff8a2a"}
BUG = ["..GGG..", ".GGGGG.", "GGGGGGG", "L.L.L.L"]
BUG_SQUASH = ["DDDDDDD", "D.D.D.D"]
PAL_BUG = {"G": "#5fb84a", "L": "#2d3b1f", "D": "#3f6b2f"}
ROCKET = ["..W..", ".WWW.", ".WBW.", ".WBW.", ".WWW.", "WWWWW", "R.W.R"]
PAL_ROCKET = {"W": "#f2f2f2", "B": "#4aa3ff", "R": "#e0503f"}
FLAME = [["..Y..", ".YOY.", "..O.."], [".Y.Y.", "..O..", "..O.."]]
PAL_FLAME = {"Y": "#ffd84a", "O": "#ff7a2a"}
HEART = [".R.R.", "RRRRR", ".RRR.", "..R.."]
PAL_HEART = {"R": "#ff5a7a"}
NOTE = [".NN", ".N.", ".N.", "NN.", "NN."]
NOTE_COLORS = ["#ff7ad9", "#6fe3ff", "#ffe56a", "#9dff7a"]
TOPHAT = ["..KKKKK..", "..KKKKK..", "..KRRRK..", "..KKKKK..", "KKKKKKKKK"]
PAL_TOPHAT = {"K": "#3a3a5c", "R": "#c2453f"}
RABBIT = ["WW.WW", "WW.WW", "WW.WW", "WWWWW", "WKWKW", "WWPWW"]
PAL_RABBIT = {"W": "#f4f4f4", "K": "#1b1b1b", "P": "#ff9ab0"}
SPARK = [".Y.", "YYY", ".Y."]
WIZHAT = ["....P....", "...PPP...", "...PYP...", "..PPPPP..", "PPPPPPPPP"]
PAL_WIZHAT = {"P": "#6a4bd6", "Y": "#ffd84a"}
FIREBALL = ["..O..", ".OYO.", "OYYYO", ".OYO.", "..O.."]
PAL_FIRE = {"O": "#ff7a2a", "Y": "#ffd84a"}
ACTS = ["pizza", "duck", "deal", "bug", "rocket", "disco", "magic", "wizard"]


def bounce(f):
    """easeOutBounce (0..1)."""
    if f < 1 / 2.75:
        return 7.5625 * f * f
    if f < 2 / 2.75:
        f -= 1.5 / 2.75
        return 7.5625 * f * f + 0.75
    if f < 2.5 / 2.75:
        f -= 2.25 / 2.75
        return 7.5625 * f * f + 0.9375
    f -= 2.625 / 2.75
    return 7.5625 * f * f + 0.984375


class Prop:
    """Aderecos de pixel art desenhados no canvas e SEMPRE recortados nos limites da cena (nada vaza)."""

    def __init__(self, app, rects):
        self.app, self.rects, self.rows_vis, self.x, self.y = app, rects, None, None, None
        self.ids = [app.c.create_rectangle(0, 0, 1, 1, fill=col, width=0, state="hidden", tags=("fxhigh", "prop"))
                    for (_, _, _, _, col, _) in rects]
        app.stack()

    @classmethod
    def grid(cls, app, rows, pal, u, flip=False):
        rects = []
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
                rects.append((i * u, j * u, (k - i) * u, u, pal[ch], j))
                i = k
        return cls(app, rects)

    def show_rows(self, n):
        self.rows_vis = n
        self.refresh()

    def place(self, x, y):
        self.x, self.y = x, y
        self.refresh()

    def refresh(self):
        if self.x is None:
            return
        a = self.app
        c = a.c
        left, top, right, bottom = a.sx, a.sy_, a.sx + a.scw, a.sy_ + a.sch
        for iid, (dx, dy, w, h, col, row) in zip(self.ids, self.rects):
            if self.rows_vis is not None and row >= self.rows_vis:
                c.itemconfigure(iid, state="hidden")
                continue
            x0, y0 = max(self.x + dx, left), max(self.y + dy, top)
            x1, y1 = min(self.x + dx + w, right), min(self.y + dy + h, bottom)
            if x1 <= x0 or y1 <= y0:
                c.itemconfigure(iid, state="hidden")
            else:
                c.coords(iid, x0, y0, x1, y1)
                c.itemconfigure(iid, state="normal")

    def delete(self):
        for iid in self.ids:
            self.app.c.delete(iid)


LAPTOP_BASE = [(0, 7, 12, 1, "#b8bec8"), (0, 8, 12, 1, "#7a808a"), (4, 7, 4, 1, "#9aa0aa")]
LAPTOP_FRAMES = [
    LAPTOP_BASE + [(0, 5, 12, 2, "#4b505a"), (0, 5, 12, 1, "#5d636d")],
    LAPTOP_BASE + [(0, 6, 12, 1, "#4b505a"), (1, 4, 10, 2, "#2a2d33")],
    LAPTOP_BASE + [(0, 6, 12, 1, "#4b505a"), (1, 2, 10, 4, "#2a2d33"), (2, 3, 8, 2, "#8fd8ff")],
    LAPTOP_BASE + [(1, 0, 10, 7, "#2a2d33"), (2, 1, 8, 5, "#8fd8ff")],
]
LAPTOP_SCREENS = [[(3, 2, 5, 1, "#e8f6ff"), (3, 4, 3, 1, "#e8f6ff")],
                  [(3, 2, 3, 1, "#e8f6ff"), (3, 3, 5, 1, "#e8f6ff"), (3, 5, 2, 1, "#e8f6ff")]]


class Laptop:
    """Notebook pixel que abre (4 frames) e depois pisca a tela, ao lado de cada ajudante."""

    def __init__(self, app, tag, ox, oy, px=2):
        self.app, self.tag, self.ox, self.oy, self.px = app, tag, ox, oy, px
        self.alive, self.jobs, self.flick = True, [], 0
        self.draw(LAPTOP_FRAMES[0])
        for k, f in enumerate((1, 2, 3)):
            self.jobs.append(app.root.after(600 + k * 170, lambda f=f: self.draw(LAPTOP_FRAMES[f])))
        self.jobs.append(app.root.after(1150, self.flicker))

    def draw(self, rects):
        if not self.alive:
            return
        c = self.app.c
        c.delete(self.tag)
        for (x, y, w, h, col) in rects:
            c.create_rectangle(self.ox + x * self.px, self.oy + y * self.px, self.ox + (x + w) * self.px,
                               self.oy + (y + h) * self.px, fill=col, width=0, tags=("helper", self.tag))
        self.app.stack()

    def flicker(self):
        if not self.alive:
            return
        self.draw(LAPTOP_FRAMES[3] + LAPTOP_SCREENS[self.flick % 2])
        self.flick += 1
        self.jobs.append(self.app.root.after(550, self.flicker))

    def stop(self):
        self.alive = False
        for j in self.jobs:
            try:
                self.app.root.after_cancel(j)
            except tk.TclError:
                pass
        self.app.c.delete(self.tag)


class Watcher:
    TAIL = 262144

    def __init__(self):
        self.cache = {}
        self.big_window = False  # True quando algum contexto passou de 200k tokens => janela de 1M
        self.result = dict(state="asleep", action="", project="Claude", tasks=None, sessions=[], busy=False)

    def helpers_for(self, f, now):
        """Sub-agentes ativos de uma sessao: <sessao>/subagents/agent-*.jsonl (+ .meta.json com 'finished')."""
        d = f.parent / f.stem / "subagents"
        out = []
        try:
            entries = [e for e in os.scandir(d) if e.name.endswith(".jsonl")]
        except OSError:
            return out
        for e in entries:
            try:
                st = e.stat()
            except OSError:
                continue
            age = now - st.st_mtime
            if age > 120:
                continue
            meta = {}
            try:
                with open(e.path[:-6] + ".meta.json", "r", encoding="utf-8") as fh:
                    meta = json.load(fh)
            except (OSError, ValueError):
                pass
            if meta.get("finished") is True:
                continue
            info = self.analyze(Path(e.path), st, sub=True)
            state = info["state"] if info["kind"] == "tool" else "thinking"
            out.append(dict(id=e.name[:-6], state=state, age=age,
                            name=str(meta.get("description") or meta.get("agentType") or tr("act.helper"))[:40]))
        out.sort(key=lambda h: h["age"])
        return out

    def analyze(self, f, st, sub=False):
        key = (st.st_mtime_ns, st.st_size, sub)
        hit = self.cache.get(str(f))
        if hit and hit[0] == key:
            return hit[1]
        info = dict(kind="idle", state="idle", action="", cwd="", tasks=None)
        try:
            with open(f, "rb") as fh:
                fh.seek(max(0, st.st_size - self.TAIL))
                data = fh.read().decode("utf-8", "ignore")
        except OSError:
            return info
        lines = data.split("\n")
        if st.st_size > self.TAIL:
            lines = lines[1:]
        entries = []
        compact_pos, compact_ts = None, None  # ultima compactacao: posicao (qtd de mensagens antes) e instante
        for ln in lines:
            is_boundary = "compact_boundary" in ln
            if '"message"' not in ln and not is_boundary:
                continue
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            if is_boundary and e.get("type") == "system" and e.get("subtype") == "compact_boundary":
                compact_pos = len(entries)
                try:
                    compact_ts = datetime.fromisoformat(str(e.get("timestamp", "")).replace("Z", "+00:00")).timestamp()
                except ValueError:
                    compact_ts = st.st_mtime  # sem timestamp no registro: usa a hora de gravacao do arquivo
                continue
            if e.get("type") in ("assistant", "user") and (sub or not e.get("isSidechain")):
                entries.append(e)
        info.update(compact_ts=compact_ts, compact_cmd=False, ctx=0, ctx_max=0)
        if compact_pos is not None:  # /compact manual em andamento: comando depois da ultima compactacao, sem nova fronteira
            for e in entries[compact_pos:]:
                c = (e.get("message") or {}).get("content")
                if e["type"] == "user" and isinstance(c, str) and "<command-name>/compact" in c:
                    info["compact_cmd"] = True
        else:
            for e in entries[-6:]:
                c = (e.get("message") or {}).get("content")
                if e["type"] == "user" and isinstance(c, str) and "<command-name>/compact" in c:
                    info["compact_cmd"] = True
        # tamanho do contexto = tokens do prompt da ultima resposta (entrada + cache lido + cache criado)
        for e in entries:
            if e["type"] == "assistant":
                u = (e.get("message") or {}).get("usage") or {}
                n = int(u.get("input_tokens") or 0) + int(u.get("cache_read_input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
                if n:
                    info["ctx"] = n
                    info["ctx_max"] = max(info["ctx_max"], n)
        if not entries:
            self.cache[str(f)] = (key, info)
            return info
        for e in reversed(entries):
            if e.get("cwd"):
                info["cwd"] = e["cwd"]
                break
        for e in reversed(entries):  # ultimo plano (TodoWrite)
            c = (e.get("message") or {}).get("content")
            if e["type"] == "assistant" and isinstance(c, list):
                tw = [b for b in c if b.get("type") == "tool_use" and b.get("name") == "TodoWrite"]
                if tw:
                    todos = (tw[-1].get("input") or {}).get("todos") or []
                    if todos:
                        info["tasks"] = dict(total=len(todos), done=sum(1 for t in todos if t.get("status") == "completed"))
                    break
        last = entries[-1]
        msg = last.get("message") or {}
        c = msg.get("content")
        blocks = c if isinstance(c, list) else [dict(type="text", text=str(c or ""))]
        if last["type"] == "assistant":
            tus = [b for b in blocks if b.get("type") == "tool_use"]
            if tus:
                t = tus[-1]
                info.update(kind="tool", state=tool_state(t.get("name", ""), t.get("input")),
                            action=action_text(t.get("name", ""), t.get("input")))
            elif msg.get("stop_reason") in ("end_turn", "stop_sequence", "max_tokens"):
                info.update(kind="text_end")
            else:
                info.update(kind="text_mid")
        else:
            res = [b for b in blocks if b.get("type") == "tool_result"]
            if res:
                info["kind"] = "toolerror" if any(b.get("is_error") for b in res) else "toolresult"
            else:
                info["kind"] = "prompt"
        self.cache[str(f)] = (key, info)
        return info

    def scan(self):
        now = time.time()
        sessions = []
        try:
            for d in os.scandir(PROJ):
                if not d.is_dir():
                    continue
                for e in os.scandir(d.path):
                    if e.name.endswith(".jsonl"):
                        try:
                            st = e.stat()
                        except OSError:
                            continue
                        if now - st.st_mtime < 1800:
                            sessions.append((st.st_mtime, Path(e.path), st))
        except OSError:
            pass
        sessions.sort(key=lambda s: -s[0])
        recs = []
        for mt, f, st in sessions[:8]:
            info = self.analyze(f, st)
            age = now - mt
            kind, stt = "", "idle"
            k = info["kind"]
            if k == "tool" and age < 900:
                stt = info["state"]
                kind = "wait" if stt == "waiting-for-you" else "busy"
            elif k in ("prompt", "toolresult", "text_mid") and age < 240:
                stt, kind = "thinking", "busy"
            elif k == "toolerror":
                if age < 8:
                    stt, kind = "error", "busy"
                elif age < 240:
                    stt, kind = "thinking", "busy"
            elif k == "text_end" and age < 8:
                stt, kind = "done", "done"
            action = info["action"] if kind in ("busy", "wait") else ""
            # compactacao: /compact em andamento, ou fronteira recem-gravada (a memoria acabou de ser reorganizada)
            cts = info.get("compact_ts")
            if info.get("compact_cmd") and age < 900:
                stt, kind, action = "compacting", "busy", "Compactando a conversa..."
            elif cts and now - cts < 20:
                stt, kind, action = "compacting", "busy", "Conversa compactada"
            # contexto quase cheio (so quando nao ha nada mais importante acontecendo)
            if info.get("ctx_max", 0) > 200_000 and not self.big_window:
                self.big_window = True  # janela de 1M detectada: lembrado em disco pelo app
            window = 1_000_000 if self.big_window else 200_000
            ctx_pct = min(info.get("ctx", 0) / window, 9.99)
            if stt == "idle" and ctx_pct >= 0.90 and age < 1800 and info.get("ctx"):
                stt, kind, action = "context-nearly-full", "wait", "Contexto %d%% cheio" % round(ctx_pct * 100)
            name = os.path.basename(info["cwd"].replace("\\", "/")) or "Claude"
            recs.append(dict(id=f.stem, name=name, st=kind, state=stt, action=action,
                             tasks=info["tasks"], age=age, path=f, ctx_pct=ctx_pct))
        helpers = []
        for x in recs:
            if x["age"] < 900:
                helpers.extend(self.helpers_for(x["path"], now))
        r = dict(state="idle" if recs else "asleep", action="", project="Claude", tasks=None, sessions=[], busy=False,
                 helpers=helpers[:8])
        if recs:
            pick = next((x for x in recs if x["st"] in ("busy", "wait")), None) or next((x for x in recs if x["st"] == "done"), None) or recs[0]
            r.update(state=pick["state"], action=pick["action"], project=pick["name"], tasks=pick["tasks"],
                     busy=pick["st"] == "busy")
            recent = [x for x in recs if x["age"] < 300]
            if len(recent) > 1:
                r["sessions"] = [dict(id=x["id"], name=x["name"], st=x["st"]) for x in recent[:5]]
        self.result = r
        return r


# ---------- app ----------
def ticker(ms):
    """Laco periodico a prova de erro: o proximo disparo e SEMPRE agendado (try/finally). Antes, uma unica excecao
    num tick matava o laco para sempre e o consumo parava de atualizar ate reiniciar o app."""
    def deco(fn):
        def run(self):
            try:
                fn(self)
            except tk.TclError:
                pass
            except Exception:  # noqa: BLE001
                log_error(fn.__name__)
            finally:
                try:
                    self.root.after(ms, lambda: run(self))
                except (tk.TclError, RuntimeError):
                    pass
        run.__name__ = fn.__name__
        return run
    return deco


def log_error(where):
    """Anota excecoes inesperadas em %APPDATA%\ClaudeBar\error.log (pythonw nao mostra console)."""
    try:
        import traceback
        CFG_DIR.mkdir(parents=True, exist_ok=True)
        f = CFG_DIR / "error.log"
        if f.exists() and f.stat().st_size > 200000:
            f.write_text("", encoding="utf-8")
        with open(f, "a", encoding="utf-8") as fh:
            fh.write("[%s] %s\n%s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), where, traceback.format_exc()))
    except Exception:  # noqa: BLE001
        pass


class Pet:
    def __init__(self):
        self.cfg = dict(x=None, y=None, topmost=True, compact=False, expanded=False, limit=0, week_limit=1900000, gags=True,
                        mode="bar", bar_x=None, bar_y=0, bar_w=0, auto_update=True, ctx_big=False)
        try:
            self.cfg.update(json.loads(CFG.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        i18n.set_lang(self.cfg.get("lang") or i18n.detect())
        self.root = tk.Tk()
        r = self.root
        r.overrideredirect(True)
        r.attributes("-topmost", bool(self.cfg["topmost"]))
        r.configure(bg="#181614")
        self.sw, self.sh = r.winfo_screenwidth(), r.winfo_screenheight()
        try:
            import ctypes
            gm = ctypes.windll.user32.GetSystemMetrics
            self.vx, self.vy, self.vw, self.vh = gm(76), gm(77), gm(78), gm(79)
            if self.vw <= 0:
                raise ValueError
        except Exception:  # noqa: BLE001
            self.vx, self.vy, self.vw, self.vh = 0, 0, self.sw, self.sh
        self.mode = self.cfg.get("mode", "bar")
        self.hour_override = None
        self.dim_zones = []
        self.helper_zone, self.helpers, self.helper_slots, self.helper_sig = 0, {}, {}, None
        self.wx_live, self.wx_preview = "clear", None
        self.fx_parts, self.star_base, self.fxs, self.fx_sky = [], {}, (1.0, 1.0), ["#20253f"] * 4
        self._cloud_off, self._star_t, self._border_col, self.border_until = 0.0, 0.0, None, 0.0
        self._cloud_base = {}
        self.booting, self.boot_t0 = False, 0.0
        self.hidden = False
        self.bar_f = 1.0
        self.card_w = max(CARD_W_MIN, min(CARD_W_MAX, int(self.cfg.get("card_w") or CARD_W)))  # largura do cartao (redimensionavel)
        self.card_status_y, self.card_base_h = STATUS_Y, BASE_H
        self.bar_u = max(BAR_U_MIN, min(2.5, float(self.cfg.get("bar_u") or 1.0)))  # escala vertical da barra
        self.x = CENTER_X
        self.claude_on = claude_logged_in()
        self.codex_on = bool(self.cfg.get("codex", True)) and codex_logged_in()
        self.codex, self.cx_t, self.cx_busy, self.cx_read_at = None, 0, False, 0.0
        self.widget_claude_done_at = 0.0
        self.bsprites, self.bd_ms, self.bd_want, self.bd_lock, self.bd_job = {}, None, None, False, None
        self.joke_on, self.joke_line, self.joke_steps, self.joke_i, self.joke_job = False, None, [], 0, None
        self.act_gen, self.act_job, self.act_props, self._hop = None, None, [], 0
        self.parts, self.parts_job = [], None
        if self.codex_on:
            try:
                self.codex = cx_read()
            except Exception:  # noqa: BLE001
                self.codex = None
        self.set_layout()
        self.height = self.base_h
        x, y = self.initial_pos()
        self.last_pos = (x, y)
        r.geometry("%dx%d+%d+%d" % (self.win_w, self.height, x, y))
        self.c = tk.Canvas(r, width=self.win_w, height=self.height, bg="#181614", highlightthickness=0)
        self.c.pack(fill="both", expand=True)

        self.f_proj = tkfont.Font(family="Segoe UI", size=-13)
        self.f_b = tkfont.Font(family="Segoe UI", size=-13, weight="bold")
        self.f_status = tkfont.Font(family="Segoe UI", size=-13)
        self.f_use = tkfont.Font(family="Segoe UI", size=-10)
        self.f_useb = tkfont.Font(family="Segoe UI", size=-10, weight="bold")
        self.f_mono = tkfont.Font(family="Consolas", size=-11, weight="bold")
        self.f_mono_s = tkfont.Font(family="Consolas", size=-10)
        self.f_small = tkfont.Font(family="Segoe UI", size=-11)
        self.f_tiny = tkfont.Font(family="Segoe UI", size=-9)
        self.f_row = tkfont.Font(family="Segoe UI", size=-13)
        self.f_head = tkfont.Font(family="Segoe UI", size=-13, weight="bold")

        self.sprites = {}
        self.watcher = Watcher()
        self.watcher.big_window = bool(self.cfg.get("ctx_big"))
        self.version = updater.local_version(HERE)
        self.update_busy = False
        self.last_pos = None
        self.w = self.watcher.result
        self.state = "asleep"
        self.char_left = self.px(CENTER_X)
        self._line2 = None
        self.flip = False
        self.walk_job = None
        self.anim_job = None
        self.idle_job = None
        self.cur_sprite = None
        self.cur_name = None
        self.cur_idx = 0
        self.quip = ""
        self.last_walk = time.time()
        self.busy_since = 0.0
        self.drag = None
        self.moved = False

        # uso
        self.data, self.status, self.plan, self.api_time = None, tr("u.waiting"), "", None
        self.local = None
        self.last_api = 0.0
        self.api_backoff = 0.0
        self.usage_busy = False
        self.busy_since = 0.0
        self.limit_claude = self.limit_codex = False
        self.shop, self.shop_rect = None, None
        self.err = ""
        self.load_cached_usage()

        self.menu = tk.Menu(r, tearoff=0)
        self.menu.add_command(label=tr("m.pill"), command=self.pill_on)
        self.menu.add_separator()
        self.menu.add_command(label=tr("m.mode"), command=self.toggle_mode)
        self.menu.add_command(label=tr("m.panel"), command=self.toggle_expand)
        self.menu.add_command(label=tr("m.reset_size"), command=self.reset_bar_width)
        self.menu.add_command(label=tr("m.compact"), command=self.toggle_compact)
        self.menu.add_command(label=tr("m.preview_day"), command=self.preview_day)
        self.menu.add_command(label=tr("m.joke"), command=self.play_gag)
        self.menu.add_command(label=tr("m.refresh"), command=lambda: self.refresh_usage(True))
        self.cx_var = tk.BooleanVar(value=bool(self.cfg.get("codex", True)))
        self.menu.add_checkbutton(label=tr("m.codex"), variable=self.cx_var, command=self.toggle_codex)
        self.menu.add_command(label=tr("m.calibrate"), command=self.calibrate)
        self.top_var = tk.BooleanVar(value=bool(self.cfg["topmost"]))
        self.menu.add_checkbutton(label=tr("m.topmost"), variable=self.top_var, command=self.toggle_top)
        self.gag_var = tk.BooleanVar(value=bool(self.cfg["gags"]))
        self.menu.add_checkbutton(label=tr("m.gags"), variable=self.gag_var, command=self.toggle_gags)
        self.fx_var = tk.BooleanVar(value=bool(self.cfg.get("fx", True)))
        self.menu.add_checkbutton(label=tr("m.fx"), variable=self.fx_var, command=self.toggle_fx)
        self.wx_var = tk.BooleanVar(value=bool(self.cfg.get("weather", True)))
        self.menu.add_checkbutton(label=tr("m.weather"), variable=self.wx_var, command=self.toggle_weather)
        wxm = tk.Menu(self.menu, tearoff=0)
        for label, key in WX_CHOICES:
            wxm.add_command(label=tr(label), command=lambda k=key: self.set_wx_preview(k))
        self.menu.add_cascade(label=tr("m.weather_preview"), menu=wxm)
        self.menu.add_command(label=tr("m.weather_loc"), command=self.ask_weather_loc)
        envm = tk.Menu(self.menu, tearoff=0)
        self.env_u, self.env_s = tk.StringVar(value=self.cfg.get("env_urban") or "auto"), tk.StringVar(value={None: "auto", True: "yes", False: "no"}[self.cfg.get("env_sea")])
        for key, lab in (("auto", "env.auto"), ("rural", "env.rural"), ("town", "env.town"), ("city", "env.city")):
            envm.add_radiobutton(label=tr(lab), value=key, variable=self.env_u,
                                 command=lambda: self.set_env("env_urban", None if self.env_u.get() == "auto" else self.env_u.get()))
        envm.add_separator()
        for key, lab in (("auto", "env.sea_auto"), ("yes", "env.sea_yes"), ("no", "env.sea_no")):
            envm.add_radiobutton(label=tr(lab), value=key, variable=self.env_s,
                                 command=lambda: self.set_env("env_sea", {"auto": None, "yes": True, "no": False}[self.env_s.get()]))
        self.menu.add_cascade(label=tr("m.env"), menu=envm)
        self.menu.add_command(label=tr("m.shop"), command=lambda: coins.open_shop(self))
        self.pile_var = tk.BooleanVar(value=self.cfg.get("show_pile", True))
        self.menu.add_checkbutton(label=tr("m.pile"), variable=self.pile_var, command=self.toggle_pile)
        self.menu.add_separator()
        self.upd_var = tk.BooleanVar(value=bool(self.cfg.get("auto_update", True)))
        self.menu.add_checkbutton(label=tr("m.autoupdate"), variable=self.upd_var, command=self.toggle_auto_update)
        self.menu.add_command(label=tr("m.check_update"), command=lambda: self.check_updates_async(manual=True))
        self.menu.add_command(label=tr("m.rollback"), command=self.rollback_update)
        self.menu.add_command(label=tr("m.version", self.version), state="disabled")
        self.menu.add_separator()
        lm = tk.Menu(self.menu, tearoff=0)  # idioma: reinicia o app para recriar todos os textos
        for code, name in i18n.LANGS:
            lm.add_command(label=("\u2713 " if code == i18n.lang() else "    ") + name, command=lambda c=code: self.set_language(c))
        self.menu.add_cascade(label=tr("m.language"), menu=lm)
        self.menu.add_command(label=tr("m.minimize"), command=self.hide_to_tray)

        c = self.c
        c.bind("<ButtonPress-1>", self.on_down)
        c.bind("<B1-Motion>", self.on_move)
        c.bind("<ButtonRelease-1>", self.on_up)
        c.bind("<Motion>", self.on_motion)
        c.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))

        self.setup_tray()
        self.draw_card()
        self.draw_backdrop()
        self.set_state("asleep", force=True)
        self.refresh_usage()
        self.poll()
        self.root.after(1000, self.tick_1s)
        self.root.after(12000, self.tick_gag)
        self.root.after(60000, self.tick_minute)
        self.root.after(90, self.fx_tick)
        self.root.after(450, self.tick_cx)
        self.root.after(1500, self.weather_loop)
        self.root.after(20000, self.update_loop)
        self.boot_start()
        self.buddy_sync()
        self.root.after(1200, self.show_update_notice)
        self.pill = None
        if self.cfg.get("pill"):
            self.root.after(900, self.pill_on)

    # ---------- util ----------
    def sprite(self, name):
        s = self.sprites.get(name)
        if s is None:
            path = ASSETS / (name + ".svg")
            if not path.exists():
                name = "idle"
                path = ASSETS / "idle.svg"
            s = self.sprites[name] = Sprite(path)
        return s

    def set_layout(self):
        """Geometria da cena/mascote conforme o modo (barra horizontal ou cartao)."""
        if self.mode == "bar":
            f = self.bar_scale()  # com o Codex ligado a cena ocupa a altura das duas linhas
            hz = self.helper_zone + self.cx_zone()  # espaco extra ao lado do mascote quando ha ajudantes
            self.win_w = int(self.cfg.get("bar_w") or min(self.sw - 24, 900)) + hz + int(132 * (f - 1))
            # cena (ceu/sol/mascote/ajudantes) so no quadrado da esquerda
            area = int(132 * f)
            self.bar_f = f
            self.sx, self.sy_, self.scw, self.sch = 6, 4, area + hz, round((BAR_H - 8) * f)
            self.cx0, self.cy0, self.carea_w, char_h = 6, 4, area, round((BAR_H - 8) * f)
            self.win_w = max(self.win_w, self.sx + self.scw + self.bar_min_w())  # nunca menor que o minimo (config antiga/invalida)
            self.base_h = self.bar_hh()
            self.K = self.SYs = self.sch / VIEW_H  # escala uniforme: o quadrado alarga sem deformar o sol
            self.lane_w = self.scw / self.K
        else:
            self.win_w = self.card_w
            sw_ = self.card_w - 2 * SCENE_X  # largura da cena segue a do cartao; a altura mantem a proporcao
            sh_ = round(sw_ * SCENE_H / SCENE_W)
            self.sx, self.sy_, self.scw, self.sch = SCENE_X, SCENE_Y, sw_, sh_
            self.cx0, self.cy0, self.carea_w, char_h = SCENE_X, SCENE_Y, sw_, sh_
            self.card_status_y = SCENE_Y + sh_ + 8
            self.card_base_h = self.card_status_y + 28
            self.base_h = self.card_base_h
            self.K = sw_ / LANE_W
            self.SYs = sh_ / VIEW_H
            self.lane_w = LANE_W
        self.base_h += self.cx_height()
        self.cw =CHAR_W * char_h / SCENE_H
        self.ch_ = CHAR_H * char_h / SCENE_H
        self.ctop = CHAR_TOP * char_h / SCENE_H
        self.char_left = self.px(self.x)

    def px(self, lane_x):
        """Posicao esquerda do mascote dentro da cena para uma coordenada de pista."""
        if self.mode == "bar":
            return (lane_x - MIN_X) / (MAX_X - MIN_X) * (self.carea_w - self.cw)
        if self.codex_on:  # cartao com Codex: Claude fica na metade esquerda, o parceiro na direita
            return 2 + (lane_x - MIN_X) / (MAX_X - MIN_X) * 58
        return lane_x * self.K

    def initial_pos(self):
        if self.mode == "bar":
            x = self.cfg["bar_x"] if self.cfg["bar_x"] is not None else self.vx + (self.sw - self.win_w) // 2
            y = self.cfg["bar_y"] if self.cfg["bar_y"] is not None else 0
            if not (self.vx - 40 <= x < self.vx + self.vw - 40 and self.vy <= y < self.vy + self.vh - 20):
                x, y = (self.sw - self.win_w) // 2, 0
        else:
            x = self.cfg["x"] if self.cfg["x"] is not None else self.sw - self.card_w - 16
            y = self.cfg["y"] if self.cfg["y"] is not None else self.sh - self.card_base_h - 60
            if not (self.vx <= x < self.vx + self.vw - 40 and self.vy <= y < self.vy + self.vh - 40):
                x, y = self.sw - self.card_w - 16, self.sh - self.card_base_h - 60
        return x, y

    def refresh_scene(self):
        self.draw_backdrop()
        if self.mode == "bar":
            self.c.tag_lower("bg")
            self.c.tag_lower("card")
            self.c.tag_raise("shade")
            self.c.tag_raise("status")
        self.c.tag_raise("char")
        self.c.tag_raise("bubble")
        self.stack()
        self.draw_limit_signs()
        self.draw_extras()

    def preview_day(self):
        """Acelera o dia (5h -> 21h em ~20s) para ver o sol atravessar o ceu."""
        if self.hour_override is not None:
            return
        self.hour_override = 5.0

        def step():
            if self.hour_override is None:
                return
            self.refresh_scene()
            self.hour_override += 0.1
            if self.hour_override > 21.0:
                self.hour_override = None
                self.refresh_scene()
                return
            self.root.after(120, step)

        step()

    def toggle_mode(self):
        self.save()
        self.joke_abort()
        self.parts_clear()
        self.mode = "card" if self.mode == "bar" else "bar"
        self.cfg["mode"] = self.mode
        for hid in list(self.helpers):  # ajudantes sao recriados no novo layout
            self.remove_helper(hid)
        self.helper_slots, self.helper_zone, self.helper_sig = {}, 0, None
        if self.mode == "bar":
            self.cfg["compact"] = False
        self.set_layout()
        self.cancel_walk()
        x, y = self.initial_pos()
        self.last_pos = (x, y)
        self.height = self.base_h
        self.c.configure(width=self.win_w, height=self.height)
        self.root.geometry("%dx%d+%d+%d" % (self.win_w, self.height, x, y))
        self.c.delete("all")
        self._line2 = None
        self.draw_backdrop()
        self.show_state(self.state)
        self.draw_card()
        self.draw_bubble()
        self.buddy_sync()
        self.save()

    def current_pos(self):
        """Posicao atual da janela; se estiver oculta/minimizada devolve a ultima posicao valida (nunca 0,0 ou -32000)."""
        try:
            if not self.hidden and self.root.state() == "normal":
                x, y = self.root.winfo_x(), self.root.winfo_y()
                if self.vx - 3000 < x < self.vx + self.vw + 3000 and self.vy - 3000 < y < self.vy + self.vh + 3000:
                    self.last_pos = (x, y)
        except tk.TclError:
            pass
        return self.last_pos

    def save(self):
        pos = self.current_pos()
        if pos:
            if self.mode == "bar":
                self.cfg["bar_x"], self.cfg["bar_y"] = pos
            else:
                self.cfg["x"], self.cfg["y"] = pos
        try:
            CFG_DIR.mkdir(parents=True, exist_ok=True)
            CFG.write_text(json.dumps(self.cfg), encoding="utf-8")
        except OSError:
            pass

    # ---------- bandeja do sistema (ao lado do volume) ----------
    CMD_TOGGLE, CMD_MODE, CMD_TOP, CMD_PREVIEW, CMD_AUTOSTART, CMD_UPDATE, CMD_QUIT = 1, 2, 3, 4, 5, 6, 9

    def setup_tray(self):
        self.hidden = False
        self.tray = None
        self.flag_ticks = 0
        try:
            t = tray.Tray("PETAI", self.tray_items)
            t.start()
            if t.ok:
                self.tray = t
        except Exception:  # noqa: BLE001
            self.tray = None
        self.root.after(250, self.poll_tray)

    def tray_items(self):
        return [
            (self.CMD_TOGGLE, tr("tray.show") if self.hidden else tr("tray.hide"), False),
            (self.CMD_MODE, tr("m.mode"), False),
            (self.CMD_TOP, tr("m.topmost"), bool(self.cfg["topmost"])),
            (self.CMD_PREVIEW, tr("m.preview_day"), False),
            None,
            (self.CMD_AUTOSTART, tr("tray.autostart"), autostart_enabled()),
            (self.CMD_UPDATE, tr("tray.update", self.version), False),
            None,
            (self.CMD_QUIT, tr("tray.quit"), False),
        ]

    def poll_tray(self):
        if self.tray:
            try:
                while True:
                    ev = self.tray.events.get_nowait()
                    if ev == "toggle":
                        self.toggle_visibility()
                    elif isinstance(ev, tuple):
                        self.on_tray_cmd(ev[1])
            except Exception:  # noqa: BLE001  (fila vazia)
                pass
        self.flag_ticks += 1
        if self.flag_ticks % 4 == 0 and SHOW_FLAG.exists():  # 2a instancia pediu para mostrar
            try:
                SHOW_FLAG.unlink()
            except OSError:
                pass
            self.show_window()
        self.root.after(250, self.poll_tray)

    def on_tray_cmd(self, cid):
        if cid == self.CMD_TOGGLE:
            self.toggle_visibility()
        elif cid == self.CMD_MODE:
            self.toggle_mode()
        elif cid == self.CMD_TOP:
            self.top_var.set(not self.top_var.get())
            self.toggle_top()
        elif cid == self.CMD_PREVIEW:
            self.preview_day()
        elif cid == self.CMD_AUTOSTART:
            set_autostart(not autostart_enabled())
        elif cid == self.CMD_UPDATE:
            self.check_updates_async(manual=True)
        elif cid == self.CMD_QUIT:
            self.quit()

    def hide_to_tray(self):
        if not self.tray:  # sem icone na bandeja nao ha como voltar: nao oculta
            return
        self.save()
        self.hidden = True
        self.root.withdraw()

    # ---------- mini pilula ----------
    def pill_on(self):
        if self.pill:
            return
        self.save()
        self.cfg["pill"] = True
        self.pill = minipill.MiniPill(self, MiniSprite, tr)
        self.hidden = True
        self.root.withdraw()
        self.save()

    def pill_off(self):
        if not self.pill:
            return
        self.pill.close()
        self.pill = None
        self.cfg["pill"] = False
        self.show_window()
        self.save()

    def show_window(self):
        if getattr(self, "pill", None):  # reabrir o app com a pilula ativa: so traz a pilula para frente
            try:
                self.pill.win.lift()
            except tk.TclError:
                pass
            return
        self.hidden = False
        self.root.deiconify()
        self.root.attributes("-topmost", bool(self.cfg["topmost"]))
        self.root.lift()

    def toggle_visibility(self):
        if getattr(self, "pill", None):
            return self.pill_off()
        if self.hidden:
            self.show_window()
        else:
            self.hide_to_tray()

    def set_language(self, code):
        if code == i18n.lang():
            return
        self.cfg["lang"] = code
        self.save()
        self.restart_app()

    def update_tray_tip(self):
        if not self.tray:
            return
        parts = ["PETAI"]
        for name, pct, _, real in self.usage_segments():
            parts.append("%s %.0f%%%s" % (name, pct, "" if real else "~"))
        self.tray.set_tooltip(" · ".join(parts))

    # ---------- atualizacao automatica ----------
    def toggle_auto_update(self):
        self.cfg["auto_update"] = self.upd_var.get()
        self.save()

    @ticker(6 * 3600 * 1000)  # de novo a cada 6 h
    def update_loop(self):
        self.check_updates_async(manual=False)

    def check_updates_async(self, manual=False):
        if self.update_busy or (not manual and not self.cfg.get("auto_update", True)):
            return
        self.update_busy = True

        def work():
            try:
                st, ver = updater.check_and_update(HERE, self.version)
                err = None
            except Exception as ex:  # noqa: BLE001  (rede, hash, sintaxe...: a instalacao fica como estava)
                st, ver, err = "error", None, str(ex)
            self.update_busy = False
            try:
                self.root.after(0, lambda: self.on_update_result(st, ver, err, manual))
            except (tk.TclError, RuntimeError):
                pass

        threading.Thread(target=work, daemon=True).start()

    def on_update_result(self, st, ver, err, manual):
        if st == "updated":
            try:
                CFG_DIR.mkdir(parents=True, exist_ok=True)
                UPDATED_FLAG.write_text(json.dumps({"from": self.version, "to": ver}), encoding="utf-8")
            except OSError:
                pass
            self.restart_app()
        elif manual:
            from tkinter import messagebox
            msg = {"uptodate": tr("upd.uptodate", self.version),
                   "dev": tr("upd.dev", ver),
                   "available": tr("upd.available", ver),
                   "error": tr("upd.error", err)}.get(st, st)
            messagebox.showinfo("PETAI", msg, parent=self.root)

    def rollback_update(self):
        from tkinter import messagebox
        if updater.rollback(HERE):
            messagebox.showinfo("PETAI", tr("upd.rolled"), parent=self.root)
            self.restart_app()
        else:
            messagebox.showinfo("PETAI", tr("upd.none"), parent=self.root)

    def restart_app(self):
        """Salva a posicao, abre uma nova instancia (que espera esta fechar) e encerra."""
        self.save()
        exe = Path(sys.executable)
        if exe.name.lower() == "python.exe" and exe.with_name("pythonw.exe").exists():
            exe = exe.with_name("pythonw.exe")
        try:
            subprocess.Popen([str(exe), str(Path(__file__).resolve()), "--restart"], cwd=str(HERE),
                             creationflags=0x00000008 | 0x00000200, close_fds=True)  # DETACHED_PROCESS | NEW_PROCESS_GROUP
        except OSError:
            return
        self.quit()

    def show_update_notice(self):
        try:
            info = json.loads(UPDATED_FLAG.read_text(encoding="utf-8"))
            UPDATED_FLAG.unlink()
        except (OSError, ValueError):
            return
        self.quip = tr("upd.updated", info.get("to", self.version))
        self.draw_bubble()

        def clear():
            self.quip = ""
            self.draw_bubble()

        self.root.after(10000, clear)

    def quit(self):
        self.save()
        if getattr(self, "tray", None):
            self.tray.stop()
        self.root.destroy()

    # ---------- interacao ----------
    def grip_zone(self, x, y):
        """Alcas de redimensionar na barra: 'w' borda direita, 'h' borda inferior, 'wh' canto."""
        return ("w" if x >= self.win_w - GRIP else "") + ("h" if y >= self.height - GRIP else "")

    def on_motion(self, e):
        z = self.grip_zone(e.x, e.y)
        self.c.configure(cursor={"w": "sb_h_double_arrow", "h": "sb_v_double_arrow", "wh": "size_nw_se"}.get(z, ""))

    def set_bar_width(self, w):
        """Redimensiona so a largura (a borda esquerda fica parada). O valor salvo exclui a cena/ajudantes."""
        base_cur = int(self.cfg.get("bar_w") or min(self.sw - 24, 900))
        off = self.win_w - base_cur
        min_w = self.sx + self.scw + self.bar_min_w()
        w = int(max(min_w, min(w, self.vw - 20)))
        if w == self.win_w:
            return
        self.cfg["bar_w"] = w - off
        self.win_w = w
        self.c.configure(width=w)
        r = self.root
        r.geometry("%dx%d+%d+%d" % (w, self.height, r.winfo_x(), r.winfo_y()))
        self.draw_card()

    def resize_bar(self, w, h):
        """Largura e altura. Altura = escala da cena, dos mascotes e das linhas (o texto fica centralizado)."""
        panel = self.panel_height() if self.cfg["expanded"] else 0
        base_rows = BAR_H + (CX_H_BAR if self.codex_on else 0)
        umax = max(1.0, min(2.5, (self.vh - 80 - panel) / base_rows))
        u = round(max(BAR_U_MIN, min(umax, (h - panel) / base_rows)), 2)
        if u == self.bar_u:
            if w:
                self.set_bar_width(w)
            return
        self.bar_u = u
        self.cfg["bar_u"] = u
        f = self.bar_scale()
        area, zone = int(132 * f), self.helper_zone + self.cx_zone()
        min_w = 6 + area + zone + self.bar_min_w()
        keep_w = int(max(min_w, min(w or self.win_w, self.vw - 20)))
        self.cfg["bar_w"] = keep_w - zone - int(132 * (f - 1))
        self.relayout()

    def set_card_width(self, w):
        """Redimensiona o cartao (cena e mascotes acompanham, mantendo a proporcao)."""
        if not w:
            return
        w = int(max(CARD_W_MIN, min(w, CARD_W_MAX, self.vw - 20)))
        if w == self.card_w:
            return
        self.card_w = w
        self.cfg["card_w"] = w
        self.relayout()

    def reset_bar_width(self):
        self.cfg["card_w"] = 0
        self.card_w = CARD_W
        self.cfg["bar_w"] = 0
        self.cfg["bar_u"] = self.bar_u = 1.0
        self.relayout()
        self.save()

    def apply_resize(self, r, e):
        w = r[2] + e.x_root - r[0] if "w" in r[4] else None
        h = r[3] + e.y_root - r[1] if "h" in r[4] else None
        if self.mode != "bar":  # cartao: a escala segue a largura (pela borda direita) ou a altura (borda de baixo/canto)
            if w is None and h is not None:
                w = r[2] * max(60, h) / float(r[3])
            return self.set_card_width(w)
        if h is None:
            self.set_bar_width(w)
        else:
            self.resize_bar(w, h)

    def on_down(self, e):
        z = self.grip_zone(e.x, e.y)
        if z:
            self.rsz, self.drag, self.rsz_t = (e.x_root, e.y_root, self.win_w, self.height, z), None, 0.0
            return
        self.rsz = None
        self.drag = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())
        self.press = (e.x, e.y)
        self.moved = False

    def on_move(self, e):
        r = getattr(self, "rsz", None)
        if r:
            if time.time() - self.rsz_t > (0.03 if (r[4] == "w" and self.mode == "bar") else 0.15):  # altura redesenha o cenario: mais espacado
                self.rsz_t = time.time()
                self.apply_resize(r, e)
            return
        if not self.drag:
            return
        if abs(e.x - self.press[0]) + abs(e.y - self.press[1]) > 4:
            self.moved = True
        if self.moved:
            self.root.geometry("+%d+%d" % (e.x_root - self.drag[0], e.y_root - self.drag[1]))

    def on_up(self, e):
        if getattr(self, "rsz", None):
            self.apply_resize(self.rsz, e)
            self.rsz = None
            self.save()
            return
        if self.moved:
            self.save()
            return
        # botao de minimizar (canto superior direito)
        if (self.mode == "bar" and e.x >= self.win_w - 24 and e.y <= self.bar_hh()) or (self.mode != "bar" and e.x >= self.card_w - 24 and e.y <= 24):
            return self.hide_to_tray()
        if self.shop_rect and self.shop_rect[0] <= e.x <= self.shop_rect[2] and self.shop_rect[1] <= e.y <= self.shop_rect[3]:
            return coins.open_shop(self)
        # clique simples
        if self.in_char(e.x, e.y):
            self.poke()
        elif self.mode == "bar":
            if e.y <= self.bar_hh() and e.x > self.win_w - 2 * (BLOCK_W + 14) - 10:
                self.toggle_expand()
        elif self.card_status_y - 4 <= e.y <= self.card_status_y + 24 and e.x > self.card_w * 0.45:
            self.toggle_expand()

    def in_char(self, x, y):
        l = self.cx0 + self.char_left
        t = self.cy0 + self.ctop
        return l <= x <= l + self.cw and t <= y <= t + self.ch_

    def poke(self):
        if self.state in ("idle", "asleep") and not self.walk_job:
            dur = self.sprite("greeting").duration
            self.show("greeting")
            self.quip = random.choice(i18n.quips())
            self.draw_bubble()
            self.root.after(int(dur * 1000), self.after_poke)

    def after_poke(self):
        self.quip = ""
        self.draw_bubble()
        if self.state in ("idle", "asleep") and not self.walk_job:
            self.show_state(self.state)

    def toggle_top(self):
        self.cfg["topmost"] = self.top_var.get()
        self.root.attributes("-topmost", self.cfg["topmost"])
        self.save()

    def toggle_gags(self):
        self.cfg["gags"] = self.gag_var.get()
        self.save()

    def toggle_expand(self):
        self.cfg["expanded"] = not self.cfg["expanded"]
        self.save()
        self.draw_card()

    def toggle_compact(self):
        if self.mode == "bar":
            return
        self.cfg["compact"] = not self.cfg["compact"]
        self.save()
        self.draw_card()
        self.buddy_sync()

    def calibrate(self):
        L = self.local
        if not L:
            return
        p5 = simpledialog.askfloat(tr("cal.title"), tr("cal.p5"), parent=self.root, minvalue=0, maxvalue=100)
        p7 = simpledialog.askfloat(tr("cal.title"), tr("cal.p7"), parent=self.root, minvalue=0, maxvalue=100)
        if p5 and L["used"] > 0:
            self.cfg["limit"] = int(L["used"] / (p5 / 100.0))
        if p7 and L["week"] > 0:
            self.cfg["week_limit"] = int(L["week"] / (p7 / 100.0))
        self.save()
        self.refresh_usage(True)

    # ---------- desenho: cartao ----------
    def draw_bar_chrome(self):
        c = self.c
        c.delete("card")
        panel_h = self.panel_height() if self.cfg["expanded"] else 0
        self.status_y = self.bar_hh() - 26
        total = self.bar_hh() + self.cx_height() + panel_h
        self.resize(total)
        W, H = self.win_w, total
        bands = 12
        for i in range(bands):
            t = i / (bands - 1)
            col = mix("#292623", "#1a1816", t)
            c.create_rectangle(0, H * i // bands, W, H * (i + 1) // bands + 1, fill=col, width=0, tags="card")
        c.create_rectangle(0, 0, W - 1, H - 1, outline=ORANGE, width=1, tags=("card", "border"))
        self._border_col = None
        c.create_line(2, 2, W - 3, 2, fill="#3a3733", tags="card")
        for i in range(3):  # alcas de redimensionar: borda direita (largura) e borda inferior (altura)
            c.create_rectangle(W - 5, H // 2 - 7 + i * 5, W - 3, H // 2 - 5 + i * 5, fill="#6a645b", width=0, tags="card")
            c.create_rectangle(W // 2 - 7 + i * 5, H - 5, W // 2 - 5 + i * 5, H - 3, fill="#6a645b", width=0, tags="card")
        c.tag_lower("card")
        self.draw_status()
        if self.cfg["expanded"]:
            self.draw_panel()
        c.tag_lower("bg")
        c.tag_lower("card")
        c.tag_raise("shade")
        c.tag_raise("status")
        c.tag_raise("char")

    def draw_card(self):
        if self.mode == "bar":
            return self.draw_bar_chrome()
        c = self.c
        c.delete("card")
        compact = self.cfg["compact"]
        panel_h = self.panel_height() if self.cfg["expanded"] else 0
        self.status_y = 8 if compact else self.card_status_y
        total = (8 + 28 if compact else self.card_base_h) + self.cx_height() + panel_h
        self.resize(total)
        W, H = self.card_w, total
        # gradiente vertical
        bands = 20
        for i in range(bands):
            t = i / (bands - 1)
            col = mix("#292623", "#1f1d1b", t / 0.45) if t < 0.45 else mix("#1f1d1b", "#181614", (t - 0.45) / 0.55)
            c.create_rectangle(0, H * i // bands, W, H * (i + 1) // bands + 1, fill=col, width=0, tags="card")
        c.create_rectangle(0, 0, W - 1, H - 1, outline=ORANGE, width=1, tags=("card", "border"))
        self._border_col = None
        c.create_line(2, 2, W - 3, 2, fill="#3a3733", tags="card")
        c.tag_lower("card")
        for t in ("bg", "char", "bubble"):
            c.itemconfigure(t, state="hidden" if compact else "normal")
        self.draw_top()
        self.draw_status()
        if self.cfg["expanded"]:
            self.draw_panel()
        if not compact:
            c.tag_raise("bg")
            c.tag_raise("char")
            c.tag_raise("bubble")

    def resize(self, new_h):
        if new_h == self.height:
            return
        r = self.root
        r.update_idletasks()
        y = r.winfo_y()
        if y + self.height / 2 > self.vy + self.vh / 2:
            y -= new_h - self.height
        y = max(self.vy, min(y, self.vy + self.vh - new_h))
        self.height = new_h
        self.c.configure(height=new_h)
        if self.mode == "bar":
            y = r.winfo_y()  # barra no topo: cresce para baixo
            y = max(self.vy, min(y, self.vy + self.vh - new_h))
        r.geometry("%dx%d+%d+%d" % (self.win_w, new_h, r.winfo_x(), y))

    def proj_color(self, name):
        cols = ["#d97757", "#6fb1e8", "#7bc47f", "#e0b04c", "#c08be0", "#e87fa6"]
        h = 0
        for ch in name or "":
            h = (h * 31 + ord(ch)) & 0xFFFFFFFF
        return cols[h % len(cols)]

    def draw_top(self):
        c = self.c
        c.delete("top")
        if self.mode == "bar":
            return self.draw_status()
        if self.cfg["compact"]:
            return
        c.create_rectangle(self.card_w - 22, 6, self.card_w - 8, 20, outline="#5a544c", width=1, tags="top")
        c.create_line(self.card_w - 19, 13, self.card_w - 11, 13, fill=FG2, tags="top")
        w = self.w
        y = PAD + 9
        sessions = w.get("sessions") or []
        if len(sessions) > 1:
            x = PAD + 2
            for s in sessions:
                col = {"busy": ORANGE, "wait": "#f0b35c", "done": "#7bc47f"}.get(s["st"], "#6b645b")
                c.create_rectangle(x, y - 2, x + 5, y + 3, fill=col, width=0, tags="top")
                tid = c.create_text(x + 9, y, text=s["name"], anchor="w", fill=self.proj_color(s["name"]), font=self.f_mono_s, tags="top")
                bb = c.bbox(tid)
                x = bb[2] + 10
        else:
            pc = self.proj_color(w.get("project"))
            c.create_rectangle(PAD + 2, y - 3, PAD + 8, y + 3, fill=pc, width=0, tags="top")
            c.create_text(PAD + 16, y, text=w.get("project", "Claude"), anchor="w", fill="#c9c3bb", font=self.f_proj, tags="top")
        t = w.get("tasks")
        if t and t.get("total"):
            cells = min(t["total"], 10)
            filled = round(t["done"] / t["total"] * cells)
            label = "%d/%d" % (t["done"], t["total"])
            lw = self.f_mono_s.measure(label)
            x = self.card_w - PAD - 6 - lw - 22
            c.create_text(x, y, text=label, anchor="w", fill=FG2, font=self.f_mono_s, tags="top")
            x -= 8
            for k in range(cells - 1, -1, -1):
                col = ORANGE if k < filled else ("#f2b49f" if k == filled and t["done"] < t["total"] else "#3a3530")
                c.create_rectangle(x - 6, y - 4, x, y + 4, fill=col, width=0, tags="top")
                x -= 8

    # ---------- desenho: cenario ----------
    def R(self, x, y, w, h, fill, extra=None):
        SCENE_W, SCENE_H, SCENE_X, SCENE_Y = self.scw, self.sch, self.sx, self.sy_
        x0 = round(x * self.K)
        x1 = round((x + w) * self.K)
        y0 = round((y - VIEW_TOP) * self.SYs)
        y1 = round((y + h - VIEW_TOP) * self.SYs)
        cloud = extra == "cloud"  # nuvens derivam: guarda uma margem extra e corta na cena a cada deslocamento (cloud_apply)
        m = (40 + int(SCENE_W * 0.1)) if cloud else 0
        x0, x1 = max(-m, x0), min(SCENE_W + m, x1)
        y0, y1 = max(0, y0), min(SCENE_H, y1)
        if x1 <= x0:
            x1 = x0 + 1 if x0 < SCENE_W else x0
        if y1 <= y0:
            y1 = y0 + 1 if y0 < SCENE_H else y0
        if x1 <= x0 or y1 <= y0:
            return
        cuts = [x0]
        for z0, z1 in self.dim_zones:  # na barra, escurece o ceu atras dos textos (sem perder o sol)
            for zx in (z0, z1):
                if x0 < zx < x1:
                    cuts.append(zx)
        cuts = sorted(set(cuts)) + [x1]
        for a, b in zip(cuts, cuts[1:]):
            mid = (a + b) / 2
            col = mix(fill, "#12100e", 0.74) if any(z0 <= mid < z1 for z0, z1 in self.dim_zones) else fill
            iid = self.c.create_rectangle(SCENE_X + a, SCENE_Y + y0, SCENE_X + b, SCENE_Y + y1, fill=col, width=0,
                                          tags=("bg", extra) if extra else "bg")
            if cloud:
                self._cloud_base[iid] = (SCENE_X + a, SCENE_Y + y0, SCENE_X + b, SCENE_Y + y1)

    def orb(self, cx, cy, r, fill):
        dy = -r
        while dy <= r:
            w = round(math.sqrt(max(r * r - dy * dy, 0)) / 3) * 3
            self.R(cx - w, cy + dy, w * 2, 3, fill)
            dy += 3

    def cloud_apply(self, off):
        """Posiciona as nuvens (base + deslocamento) recortadas nos limites da cena: nada sai da borda."""
        c = self.c
        left, right = self.sx, self.sx + self.scw
        for iid, (x0, y0, x1, y1) in self._cloud_base.items():
            a, b = max(x0 + off, left), min(x1 + off, right)
            if b <= a:
                c.itemconfigure(iid, state="hidden")
            else:
                c.coords(iid, a, y0, b, y1)
                c.itemconfigure(iid, state="normal")

    def moon_lat(self):
        loc = self.cfg.get("weather_loc") or self.cfg.get("loc") or {}
        try:
            return float(loc.get("lat", 1))
        except (TypeError, ValueError):
            return 1.0

    def draw_moon(self, mx, my, sky, mc):
        """Lua com a fase real do dia (hemisferio sul inverte o lado iluminado), halo e lado escuro com luz da Terra."""
        phase = moon_phase(datetime.now(timezone.utc))
        south = self.moon_lat() < 0
        self.orb(mx, my, 27, mix(sky[1], "#cfd8ff", 0.16 * mc))
        self.orb(mx, my, 18, mix(sky[1], "#cfd8ff", 0.24 * mc))
        rad, k = 12, math.cos(2 * math.pi * phase)
        lit = mix(sky[1], "#f6efd2", mc)
        for dy in range(-rad, rad + 1, 3):
            w = round(math.sqrt(max(rad * rad - dy * dy, 0)) / 3) * 3
            if w <= 0:
                continue
            self.R(mx - w, my + dy, w * 2, 3, mix(sky[1], "#8a93b8", 0.34 * mc))  # parte escura (luz da Terra)
            a, b = (k * w, w) if phase < 0.5 else (-w, -k * w)
            if south:
                a, b = -b, -a
            a, b = round(a / 3) * 3, round(b / 3) * 3
            if b > a:
                self.R(mx + a, my + dy, b - a, 3, lit)
        if 0.38 < phase < 0.62:  # lua cheia: crateras
            for cx_, cy_, cw_ in ((-6, -3, 6), (3, 3, 6), (-3, 6, 3), (6, -6, 3)):
                self.R(mx + cx_, my + cy_, cw_, 3, mix(sky[1], "#d4c9a2", mc))

    def draw_backdrop(self):
        c = self.c
        c.delete("bg")
        self._cloud_base = {}
        now = datetime.now()
        h = self.hour_override if self.hour_override is not None else now.hour + now.minute / 60.0 + now.second / 3600.0
        LW = self.lane_w
        tiles = list(range(0, int(LW), LANE_W))
        self.dim_zones = []
        p = palette_at(h)
        kind = self.effective_wx()
        wxp = WX.get(kind, {})
        if wxp.get("tint"):
            p["sky"] = [mix(v, wxp["tint"], wxp["amt"]) for v in p["sky"]]
            p["hill"] = [mix(v, wxp["tint"], wxp["amt"] * 0.6) for v in p["hill"]]
            p["stars"] *= 1 - wxp["amt"]
            p["cloud"] = max(p["cloud"], 0.75)
            p["cloudc"] = mix(p["cloudc"], wxp["tint"], 0.45)
        if kind == "snow":
            p["grass"] = [mix(v, "#eef3fa", 0.75) for v in p["grass"]]
            p["tuft"] = "#ffffff"
            p["hill"] = [mix(v, "#eef3fa", 0.3) for v in p["hill"]]
        clarity = wxp.get("sun", 1)
        sky = p["sky"]
        self.fx_sky = sky
        bands = 16
        band = math.ceil((GROUND_Y - VIEW_TOP) / bands)
        for i in range(bands):
            t = i / (bands - 1) * (len(sky) - 1)
            j = min(len(sky) - 2, int(t))
            self.R(0, VIEW_TOP + i * band, LW, band + 1, mix(sky[j], sky[j + 1], t - j))
        if p["stars"] > 0.02:
            for off in tiles:
                for k, (sx, sy) in enumerate(STARS):
                    sz = 4 if k % 4 == 0 else 3
                    self.R(off + sx, sy, sz, sz, mix(sky[0], "#e9e4d4", min(1, p["stars"])), "star")

        def arc(t):
            return round(LW * 0.0667 + t * LW * 0.8667), round(GROUND_Y - 50 - math.sin(math.pi * t) * (GROUND_Y - VIEW_TOP - 84))

        if 6 <= h <= 19.5:
            t = (h - 6) / 13.5
            sx, sy = arc(t)
            low = min(1, (1 - math.sin(math.pi * t)) * 1.4)
            col = mix("#fff0a0", "#ff9a3c", low)
            self.orb(sx, sy, 39, mix(sky[1], col, 0.12 * clarity))
            self.orb(sx, sy, 27, mix(sky[1], col, 0.22 * clarity))
            self.orb(sx, sy, 15, mix(sky[1], col, clarity))
            self.orb(sx, sy, 9, mix(sky[1], mix(col, "#ffffff", 0.55), clarity))
        mt = (h - 19.5) / 10 if h >= 19.5 else (h + 4.5) / 10 if h < 5.5 else -1
        if 0 <= mt <= 1:
            mx, my = arc(mt)
            self.draw_moon(mx, my, sky, max(clarity, 0.6))  # as nuvens (desenhadas depois) ja cobrem a lua; nao a deixam cinza
        if p["cloud"] > 0.02:
            cc = mix(sky[2], p["cloudc"], min(1, 0.9 * p["cloud"]))
            for off in tiles:
                for cx, cy, s in CLOUDS[:wxp.get("clouds", 3)]:
                    cx += off
                    self.R(cx + 12 * s, cy - 6, 24 * s, 6, cc, "cloud")
                    self.R(cx + 4 * s, cy, 42 * s, 6, cc, "cloud")
                    self.R(cx, cy + 6, 54 * s, 6, cc, "cloud")
                    self.R(cx + 8 * s, cy + 12, 36 * s, 3, cc, "cloud")
            self.cloud_apply(self._cloud_off)
        env = self.env_now()
        if env:
            scenery.draw(self, self.R, p, tiles, LW, h, sky, kind, env, GROUND_Y, VIEW_TOP + VIEW_H)
        else:
            far = mix(sky[3], p["hill"][0], 0.55)
            near = mix(p["hill"][0], "#000000", 0.18)

            def ridge(base, amp, f1, f2, ph, col):
                for x in range(0, int(LW), 6):
                    hg = round((base + amp * math.sin(x / f1 + ph) + amp * 0.45 * math.sin(x / f2 + ph * 2)) / 3) * 3
                    self.R(x, GROUND_Y - hg, 6, hg + 1, col)

            ridge(54, 11, 83, 37, 1, far)
            ridge(30, 8, 57, 23, 4, near)
            tc = mix(near, "#000000", 0.3)
            for off in tiles:
                for x, s in TREES:
                    x += off
                    self.R(x - 3, GROUND_Y - 6 * s, 6, 6 * s, tc)
                    self.R(x - 12 * s, GROUND_Y - 18 * s, 24 * s, 9 * s, tc)
                    self.R(x - 9 * s, GROUND_Y - 27 * s, 18 * s, 9 * s, tc)
                    self.R(x - 5 * s, GROUND_Y - 36 * s, 10 * s, 9 * s, tc)
            self.R(0, GROUND_Y, LW, 4, p["grass"][0])
            self.R(0, GROUND_Y + 4, LW, 3, p["grass"][1])
            self.R(0, GROUND_Y + 7, LW, VIEW_TOP + VIEW_H - GROUND_Y - 7, "#3b2f28")
            for x in range(14, int(LW), 47):
                self.R(x, GROUND_Y + 12 + ((x * 7) % 5), 4, 3, "#4d3e34")
            for x in range(8, int(LW), 31):
                self.R(x, GROUND_Y - 3, 3, 3, p["tuft"])
        if True:  # moldura do quadrado da cena
            c.create_rectangle(self.sx, self.sy_, self.sx + self.scw, self.sy_ + self.sch, outline="#121110", width=1, tags="bg")
        c.tag_lower("bg")
        c.tag_lower("card")
        if self.cfg["compact"] and self.mode != "bar":
            c.itemconfigure("bg", state="hidden")
        self.fx_rebuild()
        self.stack()

    # ---------- clima e efeitos visuais (vagalumes, estrelas, nuvens, chuva, brilho...) ----------
    def env_now(self):
        """(urban, coast) do ambiente: escolha manual do menu ou detectado; None = cenario padrao."""
        e = self.cfg.get("env") or {}
        urban = self.cfg.get("env_urban") or e.get("urban")
        if urban not in scenery.URBAN:
            return None
        sea = self.cfg.get("env_sea")
        return {"urban": urban, "coast": bool(e.get("coast")) if sea is None else bool(sea)}

    def set_env(self, key, val):
        self.cfg[key] = val
        self.save()
        self.refresh_scene()

    def effective_wx(self):
        if self.wx_preview:
            return self.wx_preview
        return self.wx_live if self.cfg.get("weather", True) else "clear"

    def stack(self):
        """Ordem de empilhamento: bg < efeitos baixos < mascote < efeitos altos < balao < abertura."""
        c = self.c
        for above, tag in (("bg", "fxlow"), ("fxlow", "pile"), ("pile", "buddy"), ("buddy", "helper"), ("helper", "char"), ("char", "fxhigh"), ("fxhigh", "bubble"), ("bubble", "shopbtn"), ("shopbtn", "boot")):
            if c.find_withtag(above) and c.find_withtag(tag):
                c.tag_raise(tag, above)

    def fx_hour(self):
        d = datetime.now()
        return self.hour_override if self.hour_override is not None else d.hour + d.minute / 60.0

    def fx_rebuild(self):
        c = self.c
        c.delete("fxlow")
        c.delete("fxhigh")
        self.fx_parts = []
        self.star_base = {}
        self._cloud_off = 0.0
        t0 = time.time()
        d = datetime.now()
        h = self.fx_hour()
        kind = self.effective_wx()
        self.fxs = (self.scw / 318.0, self.sch / 106.0)
        clear_sky = kind in ("clear", "partly")
        night = h >= 20.5 or h < 5.5
        fx = self.cfg.get("fx", True)

        def add(layer, k, color, **kw):
            rid = c.create_rectangle(0, 0, 1, 1, fill=color, width=0, state="hidden", tags=(layer,))
            self.fx_parts.append(dict(k=k, id=rid, **kw))
            return rid

        if fx and clear_sky and night:
            for i in range(6):
                add("fxlow", "firefly", "#d8f06a", x=18 + i * 29, y=76 + (i * 11) % 24, t0=t0 - i * 0.7, per=3.2 + i % 3)
            for i in range(2):
                add("fxlow", "shoot", "#efe3c2", x=18 + i * 155, y=12 + i * 8, t0=t0 - i * 7, per=38 + i * 19)
        if fx and clear_sky:
            for i in range(5):
                add("fxlow", "dust", "#f1ddd0", x=16 + i * 41, y=56 + i % 4 * 10, t0=t0 - i * 2, per=8 + i)
            if d.month in (9, 10, 11):
                for i in range(3):
                    add("fxlow", "leaf", "#d99453", x=22 + i * 63, y=-8, t0=t0 - i * 4, per=12 + i * 2)
        if kind in ("rain", "storm"):
            for i in range(40 if kind == "storm" else 28):
                add("fxhigh", "rain", "#bcd3ee", x=random.uniform(0, 330), t0=t0 - random.uniform(0, 3), per=random.uniform(0.5, 0.8))
            # guarda-chuva na mao de cada mascote: copa em degraus + cabo (posicionado em fx_umbrella)
            for owner, pal in (("claude", ((3, "#e0674f"), (5, "#d9534f"), (7, "#c2453f"))),
                               ("buddy", ((3, "#4a8fe0"), (5, "#3b7dd0"), (7, "#2f68b5")))):
                ids = []
                for row, (half, col) in enumerate(pal):
                    for seg in range(-half, half):
                        ids.append((row, seg, c.create_rectangle(0, 0, 1, 1, width=0, state="hidden", tags=("fxhigh",),
                                                               fill="#f3e2cf" if (seg + row) % 4 == 0 and row == 2 else col)))
                ids.append((3, 0, c.create_rectangle(0, 0, 1, 1, width=0, state="hidden", tags=("fxhigh",), fill="#4a3b33")))
                self.fx_parts.append(dict(k="umbrella", id=ids[0][2], parts=ids, owner=owner))
            if kind == "storm":
                rid = add("fxhigh", "flash", "#ffffff", t0=t0, per=7)
                c.itemconfigure(rid, stipple="gray50")
        if kind == "snow":
            for i in range(24):
                add("fxhigh", "snow", "#ffffff", x=random.uniform(0, 330), t0=t0 - random.uniform(0, 4), per=random.uniform(3.2, 4.8))
        if kind == "fog":
            for k in range(4):
                add("fxhigh", "fog", "#e8eef5", t0=t0 - k * 17, per=60 + k * 25, row=k)
        self.fx_activity_sync()

    def fx_activity_sync(self):
        """Faiscas subindo perto do mascote enquanto o Claude trabalha."""
        keep = []
        for p in self.fx_parts:
            if p["k"] == "spark":
                self.c.delete(p["id"])
            else:
                keep.append(p)
        self.fx_parts = keep
        if not (self.cfg.get("fx", True) and self.state in WORKING):
            return
        t0 = time.time()
        for i in range(3):
            rid = self.c.create_rectangle(0, 0, 1, 1, fill="#f0b35c", width=0, state="hidden", tags=("fxhigh",))
            self.fx_parts.append(dict(k="spark", id=rid, side=-1 if i % 2 == 0 else 1, row=i, t0=t0 - i * 0.8, per=2.4 + i * 0.4))
        self.stack()

    def fx_celebrate(self):
        """Brilhos ao terminar (estado 'done') + borda piscando em verde."""
        if not self.cfg.get("fx", True):
            return
        self.border_until = time.time() + 1.6
        t0 = time.time()
        for i in range(4):
            ids = [self.c.create_rectangle(0, 0, 1, 1, fill="#fff4c2", width=0, state="hidden", tags=("fxhigh",)) for _ in range(2)]
            self.fx_parts.append(dict(k="sparkle", id=ids[0], id2=ids[1], i=i, t0=t0 + i * 0.12, life=0.9))
        self.stack()

    def fx_place(self, rid, x, y, w, h, color=None):
        """Retangulo em px da cena, recortado nos limites da cena."""
        x0, y0, x1, y1 = max(0, x), max(0, y), min(self.scw, x + w), min(self.sch, y + h)
        if x1 <= x0 or y1 <= y0:
            self.c.itemconfigure(rid, state="hidden")
            return
        self.c.coords(rid, self.sx + x0, self.sy_ + y0, self.sx + x1, self.sy_ + y1)
        if color:
            self.c.itemconfigure(rid, fill=color, state="normal")
        else:
            self.c.itemconfigure(rid, state="normal")

    @staticmethod
    def arm_point(spr, shown, side, body_col):
        """Ponta do braco (centro-x, topo-y, em coordenadas do SVG) no(s) frame(s) visivel(is): o mais alto do lado pedido."""
        frames = [n for n in (shown or ()) if n in spr.frames] or [min(spr.frames)]
        best = None
        for n in frames:
            for (x, y, w, h, col) in spr.frames[n]:
                if col != body_col or w > 40 or h > 40 or y + h > 128 or y < 30:
                    continue
                ok = (138 <= x <= 200) if side == "r" else (0 <= x and x + w <= 57)
                if ok and (best is None or y < best[1]):
                    best = (x + w / 2.0, y)
        return best

    def fx_umbrella(self, p, now):
        """Guarda-chuva preso na mao do mascote: o cabo acompanha o braco do frame atual (levanta/abaixa junto);
        a copa fica acima da mao. Claude: braco direito; parceiro (espelhado): braco do lado de fora."""
        c = self.c
        if p["owner"] == "claude":
            spr = self.cur_sprite
            geo = None
            if spr:
                arm = self.arm_point(spr, getattr(self, "shown", None), "r", "#DD775B") or (151, 98)
                geo = (self.cx0 + self.char_left, self.cy0 + self.ctop, self.cw / spr.vw, spr, self.flip, arm, -11)
        else:
            g = getattr(self, "bd_geo", None) if (self.bd_ms and self.bd_visible()) else None
            geo = None
            if g:
                arm = self.arm_point(g[3], self.bd_ms.shown, "l", CX_RECOLOR["#DD775B"]) or (44, 98)
                geo = (g[0], g[1], g[2], g[3], True, arm, 11)
        if not geo:
            for _, _, rid in p["parts"]:
                c.itemconfigure(rid, state="hidden")
            return
        ox, oy, s, spr, flip, (hand_x, hand_y), canopy_off = geo

        def X(v):
            a = v - spr.vx
            return ox + (spr.vw - a if flip else a) * s

        def Y(v):
            return oy + (v - spr.vy) * s

        u = max(2.0, 9 * s)
        bob = u / 3.0 * math.sin(now * 2.2)
        dy = hand_y - 98  # quanto o braco subiu/desceu em relacao a pose parada
        cx = X(hand_x + canopy_off)
        top = max(Y(35 + dy) + bob, self.sy_ + 2)  # braco muito alto: a copa nao sai da cena
        for row, seg, rid in p["parts"]:
            if row == 3:  # cabo: da copa ate o punho
                hx = X(hand_x)
                c.coords(rid, hx - max(1.0, u / 5), top + 3 * u, hx + max(1.0, u / 5), Y(112 + dy) + bob)
            else:
                c.coords(rid, cx + seg * u, top + row * u, cx + (seg + 1) * u, top + (row + 1) * u)
            c.itemconfigure(rid, state="normal")

    def fx_update(self):
        c = self.c
        now = time.time()
        sxs, sys_ = self.fxs
        sky = getattr(self, "fx_sky", ["#20253f"] * 4)
        mx = self.char_left + self.cw / 2
        dead = []
        for p in self.fx_parts:
            k, rid = p["k"], p["id"]
            ph = ((now - p["t0"]) / p["per"]) % 1 if "per" in p else 0
            if k == "firefly":
                a = math.sin(math.pi * ph)
                s = max(2, round(3 * sxs))
                if a > 0.1:
                    self.fx_place(rid, p["x"] * sxs + 12 * sxs * ph, p["y"] * sys_ - 10 * sys_ * ph, s, s, mix(sky[1], "#d8f06a", a * 0.95))
                else:
                    c.itemconfigure(rid, state="hidden")
            elif k == "shoot":
                if 0.94 <= ph < 0.965:
                    pr = (ph - 0.94) / 0.025
                    self.fx_place(rid, p["x"] * sxs + 75 * sxs * pr, p["y"] * sys_ + 35 * sys_ * pr, max(3, round(6 * sxs)), 2, "#efe3c2")
                else:
                    c.itemconfigure(rid, state="hidden")
            elif k == "dust":
                a = max(0.0, 0.55 * min(1, ph / 0.3, (1 - ph) / 0.1))
                if a > 0.05:
                    self.fx_place(rid, p["x"] * sxs + 24 * sxs * ph, p["y"] * sys_ - 20 * sys_ * ph, 2, 2, mix(sky[2], "#f1ddd0", a))
                else:
                    c.itemconfigure(rid, state="hidden")
            elif k == "leaf":
                self.fx_place(rid, (p["x"] + 14 * math.sin(ph * 9.4)) * sxs, (-8 + ph * 125) * sys_, max(2, round(4 * sxs)), max(2, round(3 * sxs)),
                              "#d99453" if int(p["x"]) % 2 else "#b9994f")
            elif k == "rain":
                self.fx_place(rid, (p["x"] - 8 * ph) * sxs, (-10 + ph * 135) * sys_, max(1, round(2 * sxs)), max(3, round(7 * sys_)), mix(sky[1], "#bcd3ee", 0.65))
            elif k == "umbrella":
                self.fx_umbrella(p, now)
            elif k == "snow":
                s = max(2, round(3 * sxs))
                self.fx_place(rid, (p["x"] + 8 * math.sin(ph * 6.283)) * sxs, (-6 + ph * 124) * sys_, s, s, "#ffffff")
            elif k == "fog":
                self.fx_place(rid, (-110 + ph * 530) * sxs, (50 + p["row"] * 14) * sys_, max(30, round(110 * sxs)), max(3, round(10 * sys_)), mix(sky[2], "#e8eef5", 0.25))
            elif k == "flash":
                if 0.93 < ph < 0.945 or 0.947 < ph < 0.95:
                    self.fx_place(rid, 0, 0, self.scw, self.sch)
                else:
                    c.itemconfigure(rid, state="hidden")
            elif k == "spark":
                if 0.25 < ph < 0.7:
                    pr = (ph - 0.25) / 0.45
                    a = math.sin(math.pi * pr)
                    self.fx_place(rid, mx + p["side"] * 38 * self.cw / 128.0, (48 + p["row"] * 7) * sys_ - 14 * sys_ * pr, 2, 2, mix(sky[2], "#f0b35c", a))
                else:
                    c.itemconfigure(rid, state="hidden")
            elif k == "sparkle":
                age = now - p["t0"]
                if age < 0:
                    continue
                if age > p["life"]:
                    c.delete(rid)
                    c.delete(p["id2"])
                    dead.append(p)
                    continue
                r = max(2, round((2 + 3 * math.sin(math.pi * age / p["life"])) * sxs * 1.4))
                x = mx - 48 * self.cw / 128.0 + p["i"] * 19 * self.cw / 128.0
                y = (20 + (p["i"] % 3) * 16) * sys_
                self.fx_place(rid, x - r, y, 2 * r, 2, "#fff4c2")
                self.fx_place(p["id2"], x - 1, y - r + 1, 2, 2 * r, "#fff4c2")
        for p in dead:
            self.fx_parts.remove(p)
        # estrelas piscando
        if self.cfg.get("fx", True) and now - self._star_t > 0.7:
            self._star_t = now
            for sid in c.find_withtag("star"):
                if random.random() < 0.3:
                    base = self.star_base.setdefault(sid, c.itemcget(sid, "fill"))
                    cur = c.itemcget(sid, "fill")
                    c.itemconfigure(sid, fill=mix(base, sky[0], 0.55) if cur == base else base)
        # nuvens à deriva (-12 .. +22 px em ~65 s, indo e voltando)
        if self.cfg.get("fx", True):
            off = (-12 + 34 * (0.5 - 0.5 * math.cos(2 * math.pi * now / 130.0))) * sxs
            if abs(off - self._cloud_off) >= 0.5:
                self.cloud_apply(off)
                self._cloud_off = off
        # borda: brilho ao terminar / pulso quando precisa de voce
        target = ORANGE
        if now < self.border_until:
            target = mix(ORANGE, "#7bc47f", (self.border_until - now) / 1.6)
        elif self.state == "waiting-for-you" and self.cfg.get("fx", True):
            target = mix(ORANGE, "#f2a07f", 0.5 + 0.5 * math.sin(now * 4))
        if target != self._border_col:
            self._border_col = target
            c.itemconfigure("border", outline=target)
        # abertura (barra de progresso em 8 passos)
        if self.booting:
            frac = min(1.0, int((now - self.boot_t0) / 0.8 * 8) / 8.0)
            x0, y0, x1, y1 = c.coords("bootbar")[:4] if c.find_withtag("bootbar") else (0, 0, 0, 0)
            if c.find_withtag("boottrack"):
                tx0, ty0, tx1, ty1 = c.coords("boottrack")
                c.coords("bootbar", tx0, ty0, tx0 + (tx1 - tx0) * frac, ty1)

    def fx_tick(self):
        try:
            if not self.hidden and not (self.mode == "card" and self.cfg["compact"]):
                self.fx_update()
        except tk.TclError:
            pass
        except Exception:  # noqa: BLE001
            log_error("fx_tick")
        self.root.after(90, self.fx_tick)

    def boot_start(self):
        """Animacao de abertura: 'Acordando o Claude...' com barra de progresso, depois a saudacao."""
        if not self.cfg.get("fx", True) or (self.mode == "card" and self.cfg["compact"]):
            return
        self.booting = True
        self.boot_t0 = time.time()
        c = self.c
        X, Y, Wd, Hd = self.sx, self.sy_, self.scw, self.sch
        c.create_rectangle(X, Y, X + Wd, Y + Hd, fill="#171a2c", width=0, tags="boot")
        font = self.f_mono_s if Wd < 200 else self.f_mono
        c.create_text(X + Wd / 2, Y + Hd / 2 - Hd * 0.12, text="Acordando...", fill="#e8e2da", font=font, tags="boot")
        bw = min(96, Wd * 0.6)
        ty = Y + Hd / 2 + Hd * 0.14
        c.create_rectangle(X + Wd / 2 - bw / 2, ty, X + Wd / 2 + bw / 2, ty + 4, fill="#3b2f28", width=0, tags=("boot", "boottrack"))
        c.create_rectangle(X + Wd / 2 - bw / 2, ty, X + Wd / 2 - bw / 2, ty + 4, fill=ORANGE, width=0, tags=("boot", "bootbar"))
        self.stack()
        self.root.after(850, self.boot_end)

    def boot_end(self):
        self.c.delete("boot")
        self.booting = False
        if self.state in ("idle", "asleep"):
            dur = self.sprite("greeting").duration
            self.show("greeting")
            self.root.after(int(dur * 1000), lambda: self.state in ("idle", "asleep") and not self.quip_gag and self.show_state(self.state))
        else:
            self.show_state(self.state)

    # ---------- ajudantes (sub-agentes) como mini-mascotes ao lado do principal ----------
    HELPER_PITCH = 34
    MAX_HELPERS_BAR, MAX_HELPERS_CARD = 5, 4

    def helper_x(self, slot):
        """x (px do canvas) do ajudante no slot dado."""
        if self.mode == "bar":
            return self.sx + self.carea_w + 4 + self.cx_zone() + slot * self.HELPER_PITCH * self.bar_f
        return self.sx + (4, 48, 224, 268)[slot % 4]

    def helper_width(self):
        return self.cw * (0.5 if self.mode == "bar" else 0.35)

    def set_helper_zone(self, hz):
        if hz == self.helper_zone:
            return False
        self.helper_zone = hz
        if self.mode != "bar":
            return False
        self.set_layout()
        self.c.configure(width=self.win_w)
        r = self.root
        r.geometry("%dx%d+%d+%d" % (self.win_w, self.height, r.winfo_x(), r.winfo_y()))
        self.draw_backdrop()
        self.draw_card()
        return True

    def sync_helpers(self, lst):
        cap = self.MAX_HELPERS_BAR if self.mode == "bar" else self.MAX_HELPERS_CARD
        lst = lst[:cap]
        ids = [h["id"] for h in lst]
        for hid in list(self.helpers):
            if hid not in ids:
                self.remove_helper(hid)
        for h in lst:  # slot estavel: menor slot livre
            if h["id"] not in self.helper_slots:
                used = set(self.helper_slots.values())
                self.helper_slots[h["id"]] = next(s for s in range(cap) if s not in used)
        for hid in list(self.helper_slots):
            if hid not in ids:
                del self.helper_slots[hid]
        hz = round((max(self.helper_slots.values()) + 1) * self.HELPER_PITCH * self.bar_f) + 6 if self.helper_slots and self.mode == "bar" else 0
        relaid = self.set_helper_zone(hz)
        for h in lst:
            cur = self.helpers.get(h["id"])
            if cur and cur["state"] == h["state"] and not relaid:
                continue
            if cur:
                self.remove_helper(h["id"], keep_slot=True)
            self.add_helper(h, new=cur is None)
        self.stack()

    def add_helper(self, h, new=True):
        hid, slot = h["id"], self.helper_slots[h["id"]]
        spr = self.sprite(h["state"])
        tag = "hp%s" % abs(hash(hid))
        ms = MiniSprite(self, spr, tag)
        width = self.helper_width()
        x = self.helper_x(slot)
        bottom = self.cy0 + self.ctop + self.cw * spr.vh / spr.vw  # pes alinhados com os do mascote principal
        top = bottom - width * spr.vh / spr.vw
        ms.build(x, top, width)
        px = 2 if self.mode == "bar" else 2
        lap = Laptop(self, tag + "L", x + width * 0.45, bottom - 9 * px - 1, px)
        self.helpers[hid] = dict(ms=ms, lap=lap, state=h["state"])
        if new:  # cai do alto (0,4 s)
            self.c.move(tag, 0, -16)
            for k in range(1, 5):
                self.root.after(k * 80, lambda t=tag: self.c.move(t, 0, 4))

    def remove_helper(self, hid, keep_slot=False):
        cur = self.helpers.pop(hid, None)
        if cur:
            cur["ms"].stop()
            cur["lap"].stop()
        if not keep_slot:
            self.helper_slots.pop(hid, None)

    # ---------- clima: busca e menus ----------
    def fetch_weather_async(self):
        if not self.cfg.get("weather", True):
            return

        def work():
            try:
                kind, loc = fetch_weather(self.cfg)
            except Exception:  # noqa: BLE001
                kind, loc = None, None
            if loc and not self.cfg.get("weather_loc"):
                self.cfg["loc"] = loc
            try:  # ambiente do cenario (praia/capital/rural): so de vez em quando, nao a cada consulta de clima
                ll = loc or self.cfg.get("weather_loc") or self.cfg.get("loc")
                if ll and scenery.need_detect(self.cfg.get("env"), ll):
                    self.cfg["env"] = scenery.detect(ll["lat"], ll["lon"])
                    self.root.after(0, self.refresh_scene)
            except Exception:  # noqa: BLE001
                pass
            if kind and kind != self.wx_live:
                self.wx_live = kind
                try:
                    self.root.after(0, self.refresh_scene)
                except (tk.TclError, RuntimeError):
                    pass

        threading.Thread(target=work, daemon=True).start()

    @ticker(15 * 60 * 1000)
    def weather_loop(self):
        self.fetch_weather_async()

    def toggle_fx(self):
        self.cfg["fx"] = self.fx_var.get()
        self.save()
        self.refresh_scene()

    def toggle_weather(self):
        self.cfg["weather"] = self.wx_var.get()
        self.save()
        if self.cfg["weather"]:
            self.fetch_weather_async()
        self.refresh_scene()

    def set_wx_preview(self, kind):
        self.wx_preview = kind
        self.refresh_scene()

    def ask_weather_loc(self):
        s = simpledialog.askstring(tr("wxloc.title"), tr("wxloc.ask"), parent=self.root)
        if s is None:
            return
        s = s.strip()
        if not s:
            self.cfg["weather_loc"] = None
        else:
            try:
                lat, lon = (float(x) for x in s.replace(";", ",").split(","))
                self.cfg["weather_loc"] = {"lat": lat, "lon": lon}
            except ValueError:
                return
        self.save()
        self.fetch_weather_async()

    # ---------- mascote ----------
    def build_char(self, name, flip):
        c = self.c
        c.delete("char")
        spr = self.sprite(name)
        self.cur_sprite, self.cur_name, self.flip = spr, name, flip
        s = self.cw / spr.vw
        ox = self.cx0 + self.char_left
        oy = self.cy0 + self.ctop
        for n, rects in spr.frames.items():
            for (x, y, w, h, col) in rects:
                a = x - spr.vx
                if flip:
                    a = spr.vw - a - w
                b = y - spr.vy
                x0, x1 = round(ox + a * s), round(ox + (a + w) * s)
                y0, y1 = round(oy + b * s), round(oy + (b + h) * s)
                if x1 <= x0:
                    x1 = x0 + 1
                if y1 <= y0:
                    y1 = y0 + 1
                y0, y1 = max(y0, self.sy_), min(y1, self.sy_ + self.sch)  # nada fora da cena (Zzz, chapeu)
                if y1 <= y0:
                    continue
                c.create_rectangle(x0, y0, x1, y1, fill=col, width=0, state="hidden", tags=("char", "cf%d" % n))
        c.tag_raise("char")
        c.tag_raise("bubble")
        self.stack()
        if self.cfg["compact"] and self.mode != "bar":
            c.itemconfigure("char", state="hidden")
        self.draw_worn_claude(spr, s, ox, oy, flip)
        if self.limit_claude:
            c.move("char", -5000, 0)  # 100% do limite: o mascote some, fica so a placa (a animacao so troca estados, nao posicao)

    def play_timeline(self):
        if self.anim_job:
            self.root.after_cancel(self.anim_job)
            self.anim_job = None
        spr = self.cur_sprite
        if not spr:
            return
        self.cur_idx = 0
        self.shown = set()
        name = self.cur_name
        self.step_anim(name)

    def step_anim(self, name):
        if name != self.cur_name or not self.cur_sprite:
            return
        spr = self.cur_sprite
        tl = spr.timeline
        i = self.cur_idx % len(tl)
        pct, vis = tl[i]
        if not self.cfg["compact"]:
            for n in self.shown - vis:
                self.c.itemconfigure("cf%d" % n, state="hidden")
            for n in vis - self.shown:
                self.c.itemconfigure("cf%d" % n, state="normal")
        self.shown = set(vis)
        nxt = tl[i + 1][0] if i + 1 < len(tl) else 100.0
        ms = max(30, int((nxt - pct) / 100.0 * spr.duration * 1000))
        self.cur_idx = i + 1
        self.anim_job = self.root.after(ms, lambda: self.step_anim(name))

    def show(self, name, flip=False):
        self.build_char(name, flip)
        self.play_timeline()
        # agenda a troca de variante de idle quando completar 1-2 loops
        if self.idle_job:
            self.root.after_cancel(self.idle_job)
            self.idle_job = None
        if name in IDLE_VARIANTS:
            loops = 1 + random.randint(0, 1)
            self.idle_job = self.root.after(int(self.cur_sprite.duration * 1000 * loops), self.next_idle)

    def choose_idle(self, exclude=None):
        if self.limit_claude:
            return "asleep"  # 100% do limite: exausto, de plaquinha
        opts = [(n, w) for n, w in IDLE_VARIANTS.items() if n != exclude]
        pick = random.random() * sum(w for _, w in opts)
        for n, w in opts:
            if pick < w:
                return n
            pick -= w
        return opts[-1][0]

    def next_idle(self):
        self.idle_job = None
        if self.state == "idle" and not self.walk_job and not self.quip_gag:
            self.show(self.choose_idle(self.cur_name))

    quip_gag = False

    def show_state(self, s):
        self.show(self.choose_idle() if s == "idle" else s)

    def set_state(self, s, force=False):
        if s == self.state and not force:
            return
        prev = self.state
        self.joke_abort()
        self.cancel_walk()
        self.state = s
        self.quip_gag = False
        if s != "idle":
            self.place(CENTER_X)
        if prev == "asleep" and s not in ("asleep",):
            # acorda com a saudacao antes da atividade
            self.show("greeting")
            dur = self.sprite("greeting").duration
            self.root.after(int(dur * 1000), lambda: self.state == s and self.show_state(s))
        else:
            self.show_state(s)
        if s not in ("idle", "asleep", "done") and not self.busy_since:
            self.busy_since = time.time()
        if s in ("idle", "asleep", "done"):
            self.busy_since = 0.0
        self.last_walk = time.time()
        self.draw_status()
        self.draw_bubble()
        self.fx_activity_sync()
        if s == "done" and prev != "done":
            self.fx_celebrate()
            self.confetti()
            if self.bd_want != "writing":
                self.bd_transient("greeting")  # parceiro cumprimenta quando o Claude termina

    def place(self, lane_x):
        nl = self.px(lane_x)
        dx = nl - self.char_left
        self.char_left = nl
        self.x = lane_x
        if dx:
            self.c.move("char", dx, 0)

    def cancel_walk(self):
        if self.walk_job:
            self.root.after_cancel(self.walk_job)
            self.walk_job = None

    def walk_to(self, to):
        self.cancel_walk()
        ms = abs(to - self.x) / WALK_SPEED * 1000
        self.last_walk = time.time()
        self.show("walking", to < self.x)
        start_left, end_left = self.char_left, self.px(to)
        t0 = time.time()
        self.draw_status(state_label("walking"))

        def step():
            if self.state != "idle":
                self.walk_job = None
                return
            f = min(1.0, (time.time() - t0) * 1000 / max(ms, 1))
            cur = start_left + (end_left - start_left) * f
            self.c.move("char", cur - self.char_left, 0)
            self.char_left = cur
            self.draw_bubble()
            if f >= 1.0:
                self.x = to
                self.walk_job = None
                self.show_state("idle")
                self.draw_status()
                return
            self.walk_job = self.root.after(40, step)

        step()

    def play_gag(self, manual=True):
        """Piada. Com Claude e Codex logados: dialogo entre os dois (um conta, o outro responde).
        Com so um logado: o mascote conta a piada para o usuario. manual=True (menu) funciona em qualquer estado."""
        if self.joke_on:
            return
        if not manual and (self.state != "idle" or self.walk_job or self.quip or self.w.get("busy") or self.bd_lock):
            return
        if random.random() < 0.4:  # as vezes, em vez de piada: uma animacao extra com aderecos
            return self.play_act()
        duo = bool(self.claude_on and self.codex_on and self.bd_visible())
        if duo:
            a, b = random.sample(["claude", "codex"], 2)
            roles = {"A": a, "B": b}
            steps = [(roles.get(r, r), txt, anim) for r, txt, anim in random.choice(i18n.jokes_duo())]
        else:
            who = "codex" if (self.codex_on and not self.claude_on and self.bd_visible()) else "claude"
            steps = [(who, txt, anim) for txt, anim in random.choice(i18n.jokes_solo())]
        self.cancel_walk()
        self.quip = ""
        self.joke_on, self.joke_steps, self.joke_i = True, steps, 0
        self.joke_step()

    def joke_step(self):
        if not self.joke_on:
            return
        who, text, anim = self.joke_steps[self.joke_i]
        self.joke_line = (who, text)
        name = "gag-" + anim
        if who == "claude":
            self.quip_gag = True
            self.show(name)
        else:
            self.bd_lock = True
            self.bd_show(name)
        self._line2 = None
        self.draw_bubble()
        if self.mode == "bar":
            self.draw_status()
        ms = int(1000 * min(6.5, 2.8 + 0.06 * len(text)))
        self.joke_job = self.root.after(ms, self.joke_next)

    # ---------- animacoes extras: aderecos que se movem pela cena ----------
    def play_act(self, name=None):
        """Toca uma animacao extra (pizza, pato, oculos, bug, foguete, disco). Bloqueia piadas/passeios enquanto roda."""
        if self.joke_on:
            return
        name = name or random.choice(ACTS)
        self.cancel_walk()
        self.quip = ""
        self.joke_on = True
        self.act_props = []
        self.act_gen = getattr(self, "act_" + name)()
        self.act_step()

    def act_step(self):
        if self.act_gen is None:
            return
        try:
            ms = next(self.act_gen)
        except StopIteration:
            return self.act_end()
        self.act_job = self.root.after(max(15, int(ms)), self.act_step)

    def act_cleanup(self):
        if self.act_job:
            try:
                self.root.after_cancel(self.act_job)
            except tk.TclError:
                pass
        for pr in self.act_props:
            pr.delete()
        self.act_props, self.act_gen, self.act_job = [], None, None
        self.hop(0)
        self.quip_gag, self.joke_line, self.joke_on = False, None, False

    def act_end(self):
        self.act_cleanup()
        self._line2 = None
        self.draw_bubble()
        if self.mode == "bar":
            self.draw_status()
        if not self.walk_job:
            self.show_state(self.state)
        self.last_walk = time.time()

    def act_abort(self):
        self.act_cleanup()

    def act_geo(self):
        """Conversores do espaco do sprite (viewBox) para o canvas, escala e 'pixel' dos aderecos."""
        spr = self.cur_sprite or self.sprite("idle")
        s = self.cw / spr.vw
        ox, oy = self.cx0 + self.char_left, self.cy0 + self.ctop
        return (lambda v: ox + (v - spr.vx) * s), (lambda v: oy + (v - spr.vy) * s), s, max(2, round(11 * s))

    def say(self, text):
        self.joke_line = ("claude", text)
        self._line2 = None
        self.draw_bubble()
        if self.mode == "bar":
            self.draw_status()

    def hop(self, dy):
        d = dy - self._hop
        if d:
            self.c.move("char", 0, d)
            self._hop = dy

    def act_pose(self, name):
        self.hop(0)
        self.quip_gag = True
        self.show(name)

    def act_prop(self, pr):
        self.act_props.append(pr)
        return pr

    def tween(self, secs, fn, step=40):
        t0 = time.time()
        while True:
            f = (time.time() - t0) / secs
            if f >= 1:
                fn(1.0)
                return
            fn(f)
            yield step

    # -- particulas independentes (coracoes, confete, notas) --
    def parts_add(self, prop, x, y, vx, vy, g, life, sway=0.0, delay=0.0):
        self.parts.append(dict(prop=prop, x=x, y=y, vx=vx, vy=vy, g=g, life=life, sway=sway, t0=time.time() + delay,
                               ph=random.random() * 6.28))
        if not self.parts_job:
            self.parts_job = self.root.after(60, self.parts_tick)

    def parts_tick(self):
        now, keep = time.time(), []
        for q in self.parts:
            dt = now - q["t0"]
            if dt < 0:
                keep.append(q)
                continue
            if dt > q["life"]:
                q["prop"].delete()
                continue
            q["prop"].place(q["x"] + q["vx"] * dt + q["sway"] * math.sin(dt * 5 + q["ph"]),
                            q["y"] + q["vy"] * dt + 0.5 * q["g"] * dt * dt)
            keep.append(q)
        self.parts = keep
        self.parts_job = self.root.after(60, self.parts_tick) if keep else None

    def parts_clear(self):
        for q in self.parts:
            q["prop"].delete()
        self.parts = []

    def hearts_between(self):
        """Coracoes subindo entre os dois mascotes quando se cumprimentam."""
        if not self.bd_visible():
            return
        X, Y, s, u = self.act_geo()
        bx, bw = self.bd_geom()
        mid = (X(97.5) + bx + bw / 2) / 2
        for i in range(6):
            pr = Prop.grid(self, HEART, PAL_HEART, max(2, u // 2 + 1))
            self.parts_add(pr, mid + random.uniform(-26, 26) * s, Y(100), random.uniform(-10, 10), -self.sch * 0.25, 0, 2.6,
                           sway=7 * s, delay=i * 0.3)

    def confetti(self):
        if not self.cfg.get("fx", True):
            return
        X, Y, s, u = self.act_geo()
        cols = ["#ff5a7a", "#ffd84a", "#6fe3ff", "#9dff7a", "#ff7ad9", "#ffffff"]
        for i in range(26):
            w = random.choice((u // 2 + 1, u // 2 + 2))
            pr = Prop(self, [(0, 0, w, w + 1, random.choice(cols), 0)])
            self.parts_add(pr, self.sx + random.uniform(0.05, 0.95) * self.scw, self.sy_ - 3 * u, random.uniform(-14, 14),
                           self.sch * random.uniform(0.35, 0.55), self.sch * 0.25, 2.6, sway=6, delay=random.uniform(0, 0.8))

    # -- os atos --
    def act_pizza(self):
        X, Y, s, u = self.act_geo()
        pz = self.act_prop(Prop.grid(self, PIZZA, PAL_PIZZA, u))
        cx = X(97.5) - 3.5 * u
        self.say(tr("q.pizza"))
        self.act_pose("gag-dance")
        y_top, y_mouth = self.sy_ - 8 * u, Y(104)
        yield from self.tween(1.0, lambda f: pz.place(cx, y_top + (y_mouth - y_top) * f * f))
        self.act_pose("idle")
        for n in (4, 2, 0):  # tres mordidas
            self.hop(-u)
            yield 140
            self.hop(0)
            pz.show_rows(n)
            yield 520
        yield 500

    def act_duck(self):
        X, Y, s, u = self.act_geo()
        u = max(2, round(7 * s))  # patinho de borracha: menor que o mascote
        gy = Y(156) - 8 * u
        x_start, x_stop = self.sx + self.scw, X(172)
        dk = self.act_prop(Prop.grid(self, DUCK, PAL_DUCK, u, flip=True))
        self.act_pose("idle")
        yield from self.tween(2.0, lambda f: dk.place(x_start + (x_stop - x_start) * f, gy - (u // 2 if int(f * 16) % 2 else 0)))
        self.say(tr("q.duck1"))
        self.act_pose("gag-prompt")
        yield 3000
        self.say(tr("q.duck2"))
        self.act_pose("gag-dance")
        yield 2600
        dk.delete()
        self.act_props.remove(dk)
        dk = self.act_prop(Prop.grid(self, DUCK, PAL_DUCK, u))
        self.joke_line = None
        self.act_pose("idle")
        yield from self.tween(1.6, lambda f: dk.place(x_stop + (x_start - x_stop) * f, gy - (u // 2 if int(f * 12) % 2 else 0)))

    def act_deal(self):
        X, Y, s, u = self.act_geo()
        gl = self.act_prop(Prop(self, [(0, 0, 22 * s, 18 * s, "#0b0b0b", 0), (54 * s, 0, 22 * s, 18 * s, "#0b0b0b", 0),
                                       (22 * s, 4 * s, 32 * s, 5 * s, "#0b0b0b", 0), (4 * s, 3 * s, 6 * s, 4 * s, "#ffffff", 0),
                                       (58 * s, 3 * s, 6 * s, 4 * s, "#ffffff", 0)]))
        gx, gy = X(60), Y(78)
        y0 = self.sy_ - 20 * s
        self.act_pose("idle")
        yield from self.tween(0.9, lambda f: gl.place(gx, y0 + (gy - y0) * bounce(f)))
        self.say(tr("q.deal"))
        yield 2800
        yield from self.tween(0.5, lambda f: gl.place(gx, gy - (gy - y0) * f * f))

    def act_bug(self):
        X, Y, s, u = self.act_geo()
        u = max(2, round(6 * s))  # o bug e pequeno
        gy = Y(156) - 4 * u
        x_start, x_stop = self.sx + self.scw, X(150)
        bug = self.act_prop(Prop.grid(self, BUG, PAL_BUG, u))
        self.act_pose("idle")
        yield from self.tween(3.0, lambda f: bug.place(x_start + (x_stop - x_start) * f, gy - (u // 2 if int(f * 22) % 2 else 0)))
        self.say(tr("q.bug1"))
        self.act_pose("error")
        for _ in range(2):
            self.hop(-u)
            yield 160
            self.hop(0)
            yield 160
        self.hop(-3 * u)
        yield 200
        self.hop(0)
        bx, by = bug.x, bug.y
        bug.delete()
        self.act_props.remove(bug)
        sq = self.act_prop(Prop.grid(self, BUG_SQUASH, PAL_BUG, u))
        sq.place(bx, gy + 2 * u)
        for k in range(5):  # estrelinhas do impacto
            st = Prop(self, [(0, 0, max(2, u // 2), max(2, u // 2), "#ffe56a", 0)])
            ang = k * 1.26
            self.parts_add(st, bx + 3 * u, gy + 2 * u, math.cos(ang) * 40 * s, -abs(math.sin(ang)) * 60 * s - 10, 120 * s, 0.7)
        self.say(tr("q.bug2"))
        self.act_pose("gag-dance")
        yield 2600

    def act_rocket(self):
        X, Y, s, u = self.act_geo()
        x = X(170)
        gy = Y(156) - 7 * u
        rk = self.act_prop(Prop.grid(self, ROCKET, PAL_ROCKET, u))
        fl = [self.act_prop(Prop.grid(self, f, PAL_FLAME, u)) for f in FLAME]
        for f_ in fl:
            f_.show_rows(0)
        self.say(tr("q.rocket"))
        self.act_pose("gag-deploy")
        t0 = time.time()
        while time.time() - t0 < 1.0:  # contagem: o foguete treme
            j = random.choice((-1, 0, 1)) * (u // 2 or 1)
            rk.place(x + j, gy)
            k = int((time.time() - t0) * 10) % 2
            for i_, f_ in enumerate(fl):
                f_.show_rows(3 if i_ == k else 0)
                f_.place(x + j, gy + 7 * u)
            yield 60
        top = self.sy_ - 16 * u

        def fly(f):
            y = gy + (top - gy) * f * f
            rk.place(x, y)
            k = int(f * 30) % 2
            for i_, f_ in enumerate(fl):
                f_.show_rows(3 if i_ == k else 0)
                f_.place(x, y + 7 * u)

        yield from self.tween(1.8, fly)
        yield 300

    def act_disco(self):
        X, Y, s, u = self.act_geo()
        self.say(tr("q.disco"))
        self.act_pose("gag-dance")
        for i in range(14):
            self.hop(-u if i % 2 else 0)
            pr = Prop.grid(self, NOTE, {"N": random.choice(NOTE_COLORS)}, max(2, u // 2 + 1))
            self.parts_add(pr, X(97.5) + random.uniform(-40, 40) * s, Y(70), random.uniform(-10, 10), -self.sch * 0.3, 0, 1.6,
                           sway=6 * s)
            yield 330
        self.hop(0)
        yield 400

    def sparkles(self, x, y, n, s, spread=50, life=0.9):
        cols = ["#ffe56a", "#ff7ad9", "#6fe3ff", "#ffffff"]
        for k in range(n):
            ang = k * 6.28 / n + random.random()
            pr = Prop.grid(self, SPARK, {"Y": random.choice(cols)}, max(2, round(4 * s)))
            self.parts_add(pr, x, y, math.cos(ang) * spread * s, math.sin(ang) * spread * s - 10, 60 * s, life)

    def act_magic(self):
        """Truque de mágica: cartola cai, coelho sai de dentro dela."""
        X, Y, s, u = self.act_geo()
        u = max(2, round(11 * s))
        gy = Y(156)
        hx = X(145)
        rb = self.act_prop(Prop.grid(self, RABBIT, PAL_RABBIT, u))  # criado antes: fica atras da cartola
        hat = self.act_prop(Prop.grid(self, TOPHAT, PAL_TOPHAT, u))
        rb.place(hx + 2 * u, gy)  # fora de vista (abaixo do chao) ate sair
        rb.show_rows(0)
        self.say(tr("q.magic1"))
        self.act_pose("gag-deploy")
        y0, y1 = self.sy_ - 6 * u, gy - 5 * u
        yield from self.tween(0.8, lambda f: hat.place(hx, y0 + (y1 - y0) * bounce(f)))
        self.sparkles(hx + 4.5 * u, y1, 10, s)
        yield 450
        rb.show_rows(None)
        yield from self.tween(0.8, lambda f: rb.place(hx + 2 * u, y1 + 2 * u - 9 * u * f))
        self.say(tr("q.magic2"))
        self.act_pose("gag-dance")
        top = y1 - 7 * u
        x2 = hx + 2 * u
        for _ in range(2):  # pulinhos do coelho
            yield from self.tween(0.45, lambda f: rb.place(x2 - 12 * u * f * 0.5, top + (-6 * u * math.sin(f * math.pi))))
            x2 -= 6 * u
        yield 400
        self.sparkles(x2, top, 8, s, life=0.7)
        rb.delete()
        self.act_props.remove(rb)
        yield 400
        hat.delete()
        self.act_props.remove(hat)
        self.sparkles(hx + 4.5 * u, y1, 8, s, life=0.7)
        yield 600

    def act_wizard(self):
        """Chapeu de mago cai na cabeca, bola de fogo atravessa a cena."""
        X, Y, s, u = self.act_geo()
        u = max(2, round(9 * s))
        wz = self.act_prop(Prop.grid(self, WIZHAT, PAL_WIZHAT, u))
        wx, wy = X(97.5) - 4.5 * u, Y(70) - 5 * u
        y0 = self.sy_ - 6 * u
        self.act_pose("idle")
        yield from self.tween(0.8, lambda f: wz.place(wx, y0 + (wy - y0) * bounce(f)))
        self.sparkles(wx + 4.5 * u, wy, 10, s)
        self.say(tr("q.wizard1"))
        self.act_pose("gag-deploy")
        yield 900
        fb = self.act_prop(Prop.grid(self, FIREBALL, PAL_FIRE, u))
        fx0, fx1, fy = X(130), self.sx + self.scw - 3 * u, Y(110)
        n = [0]

        def fly(f):
            fb.place(fx0 + (fx1 - fx0) * f, fy - 4 * u * math.sin(f * math.pi))
            n[0] += 1
            if n[0] % 3 == 0:
                tr_ = Prop(self, [(0, 0, max(2, u // 2), max(2, u // 2), random.choice(("#ff7a2a", "#ffd84a")), 0)])
                self.parts_add(tr_, fb.x + u, fb.y + 2 * u, -20, random.uniform(-10, 10), 0, 0.5)

        yield from self.tween(1.5, fly)
        fb.delete()
        self.act_props.remove(fb)
        self.sparkles(fx1, fy, 10, s, spread=60)
        self.say(tr("q.wizard2"))
        self.act_pose("error")
        yield 2800

    def joke_unspeak(self):
        """Devolve quem estava falando ao estado normal."""
        if not self.joke_line:
            return
        if self.joke_line[0] == "claude":
            self.quip_gag = False
            if not self.walk_job:
                self.show_state(self.state)
        else:
            self.bd_lock = False
            self.bd_show(self.bd_pick())

    def joke_next(self):
        self.joke_job = None
        if not self.joke_on:
            return
        self.joke_unspeak()
        self.joke_i += 1
        if self.joke_i >= len(self.joke_steps):
            return self.joke_end()
        self.joke_step()

    def joke_end(self):
        self.joke_on, self.joke_line = False, None
        self._line2 = None
        self.draw_bubble()
        if self.mode == "bar":
            self.draw_status()
        self.last_walk = time.time()

    def joke_abort(self):
        if not self.joke_on:
            return
        if self.act_gen is not None:
            return self.act_abort()
        if self.joke_job:
            try:
                self.root.after_cancel(self.joke_job)
            except tk.TclError:
                pass
            self.joke_job = None
        self.joke_unspeak()
        self.joke_on, self.joke_line = False, None

    # ---------- balao de fala ----------
    def draw_bubble(self):
        c = self.c
        c.delete("bubble")
        txt = self.w.get("action") or ""
        txt = txt or self.quip
        if self.joke_line:
            txt = "%s: %s" % ("Claude" if self.joke_line[0] == "claude" else "Codex", self.joke_line[1])
        if self.mode == "bar":  # na barra o texto fica na 2a linha, sem balao
            if txt != self._line2:
                self._line2 = txt
                self.draw_status()
            return
        if self.cfg["compact"]:
            return
        if not txt:
            return
        SCENE_X, SCENE_Y, SCENE_W = self.sx, self.sy_, self.scw
        cx = SCENE_X + self.char_left + 64
        on_left = (cx - SCENE_X) > 159
        avail = (cx - SCENE_X if on_left else SCENE_W - (cx - SCENE_X)) - 54
        maxw = max(90, min(250, avail)) - 16
        # quebra em ate 2 linhas
        words, lines, cur = txt.split(), [], ""
        for wd in words:
            t = (cur + " " + wd).strip()
            if self.f_mono.measure(t) <= maxw or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = wd
        lines.append(cur)
        if len(lines) > 3:
            lines = lines[:3]
            lines[2] += "..."
        for i, ln in enumerate(lines):
            if self.f_mono.measure(ln) > maxw:
                while ln and self.f_mono.measure(ln + "...") > maxw:
                    ln = ln[:-1]
                lines[i] = ln + "..."
        w = max(self.f_mono.measure(l) for l in lines) + 16
        h = 13 * len(lines) + 6
        left = max(12, cx - SCENE_X - 42 - w) if on_left else min(SCENE_W - w - 12, cx - SCENE_X + 42)
        x0, y0 = SCENE_X + left, SCENE_Y + 36
        x1, y1 = x0 + w, y0 + h
        n = 3
        pts = [x0, y0 + n, x0 + n, y0 + n, x0 + n, y0, x1 - n, y0, x1 - n, y0 + n, x1, y0 + n, x1, y1 - n,
               x1 - n, y1 - n, x1 - n, y1, x0 + n, y1, x0 + n, y1 - n, x0, y1 - n]
        c.create_polygon(pts, fill="#fffdf5", outline="", tags="bubble")
        if on_left:
            c.create_rectangle(x1, y0 + 8, x1 + 3, y0 + 11, fill="#fffdf5", width=0, tags="bubble")
            c.create_rectangle(x1 + 3, y0 + 8, x1 + 6, y0 + 11, fill="#fffdf5", width=0, tags="bubble")
        else:
            c.create_rectangle(x0 - 3, y0 + 8, x0, y0 + 11, fill="#fffdf5", width=0, tags="bubble")
            c.create_rectangle(x0 - 6, y0 + 8, x0 - 3, y0 + 11, fill="#fffdf5", width=0, tags="bubble")
        for i, ln in enumerate(lines):
            c.create_text(x0 + 8, y0 + 3 + i * 13 + 6, text=ln, anchor="w", fill="#1f1d1b", font=self.f_mono, tags="bubble")
        c.tag_raise("bubble")
        self.stack()

    # ---------- linha de status + uso ----------
    def login_hint(self):
        """Aviso quando falta login na CLI (vazio se o Claude esta logado)."""
        if self.claude_on:
            return ""
        if self.codex_on:
            return tr("hint.claude")
        return tr("hint.none")

    def usage_segments(self):
        now = datetime.now(timezone.utc)
        segs = []
        if not self.claude_on:
            return segs
        w5 = cb.window_of(self.data, "five_hour")
        w7 = cb.window_of(self.data, "seven_day")
        if w5:
            live = bool(w5[1] and w5[1] > now)
            segs.append(("5h", w5[0] if live else 0, cb.fmt_dur(w5[1] - now) if live and w5[1] else "-", True))
        elif self.local:
            L = self.local
            pct = min(L["used"] / L["limit"], 1.0) * 100
            segs.append(("5h", pct, cb.fmt_dur(L["reset"] - now) if L["active"] and L["reset"] else "-", False))
        if w7:
            segs.append(("7d", w7[0], cb.fmt_dur(w7[1] - now) if w7[1] else "-", True))
        elif self.local:
            lim = max(int(self.cfg.get("week_limit") or 0), 1)
            segs.append(("7d", min(self.local["week"] / lim, 1.0) * 100, "", False))
        return segs

    def seg_color(self, pct):
        return "#ef6a5a" if pct >= 90 else "#f0b35c" if pct >= 70 else ORANGE

    def short_dur(self, s):
        m = re.match(r"(?:(\d+)d )?(?:(\d+)h)?(?:(\d+)m)?", s)
        if not m or not s or s == "-":
            return s
        d, h, mi = (int(x) if x else 0 for x in m.groups())
        return "%dd" % d if d else "%dh" % h if h else "%dm" % mi

    def fit(self, text, font, maxw):
        if maxw <= 0:
            return ""
        if font.measure(text) <= maxw:
            return text
        while text and font.measure(text + "…") > maxw:
            text = text[:-1]
        return text + "…"

    def draw_mini_row(self, tag, y0, hh, name, name_col, dot, lab, blocks, hi, fill_fn, track, minimize=False):
        """Linha compacta da barra mini: [bolinha nome . estado] ... [5h  17%] [7d  51%] (barras finas)."""
        c = self.c
        W = self.win_w
        ty = y0 + hh * 0.40
        by = y0 + hh * 0.72
        xr = W - 30
        if minimize:
            bx = W - 22
            my = y0 + hh / 2 - 8
            c.create_rectangle(bx, my, bx + 14, my + 16, outline="#5a544c", width=1, tags=tag)
            c.create_line(bx + 3, my + 8, bx + 11, my + 8, fill=FG2, tags=tag)
        for title, pct, txt, dur in reversed(blocks):
            xl = xr - MINI_W
            col = fill_fn(pct)
            tid = c.create_text(xl, ty, text=title, anchor="w", fill=FG2, font=self.f_small, tags=tag)
            if dur:  # tempo ate o reset, bem pequeno ao lado do titulo
                c.create_text(c.bbox(tid)[2] + 3, ty + 1, text=dur, anchor="w", fill=FG3, font=self.f_tiny, tags=tag)
            c.create_text(xr, ty, text=txt, anchor="e", fill=col if pct >= 0.7 else "#d9d3ca", font=self.f_b, tags=tag)
            c.create_rectangle(xl, by, xr, by + 4, fill=track, width=0, tags=tag)
            if pct:
                c.create_rectangle(xl, by, xl + (xr - xl) * min(pct, 1), by + 4, fill=col, width=0, tags=tag)
            xr = xl - 12
        x = self.sx + self.scw + 12
        limit = xr - 4
        c.create_oval(x, ty - 4, x + 9, ty + 5, outline=dot[0], fill=dot[1], tags=tag)
        tid = c.create_text(x + 15, ty, text=self.fit(name, self.f_b, max(30, limit - x - 15)), anchor="w", fill=name_col, font=self.f_b, tags=tag)
        x = c.bbox(tid)[2] + 6
        if lab and limit - x > 40:
            c.create_text(x, ty, text=self.fit("· " + lab, self.f_status, limit - x), anchor="w", fill=FG, font=self.f_status, tags=tag)

    def draw_bar_info(self, label=None):
        """Barra horizontal: [cena+mascote] [projeto/estado/acao] [tarefas] [5h] [7d]."""
        c = self.c
        c.delete("status")
        c.delete("top")
        c.delete("shade")
        W = self.win_w
        w = self.w
        rows, head, weeks = self.panel_rows()
        if self.mini:
            mb = []
            durs = {n: d for n, _, d, _ in self.usage_segments()}
            if rows and self.claude_on:
                mb.append(("5h", rows[0][2], "%.0f%%" % (rows[0][2] * 100), self.short_dur(durs.get("5h", "")).replace("-", "")))
            if weeks and self.claude_on:
                mb.append(("7d", weeks[0][2], "%.0f%%" % (weeks[0][2] * 100), self.short_dur(durs.get("7d", "")).replace("-", "")))
            lab = label if label is not None else (tr("limit.status") if self.limit_claude else state_label(self.state))
            live = self.state not in ("idle", "asleep")
            self.draw_mini_row("status", 0, self.bar_hh(), w.get("project", "Claude"), self.proj_color(w.get("project", "Claude")),
                               (ORANGE, ORANGE if live else ""), lab, mb, "#ef6a5a", lambda pc: self.seg_color(pc * 100), TRACK, minimize=True)
            return
        blocks = []
        if rows and self.claude_on:
            r = rows[0]
            blocks.append((tr("u.session5"), r[1], r[2], r[3]))
        if weeks and self.claude_on:
            r = weeks[0]
            blocks.append((tr("u.week7"), r[1], r[2], r[3]))
        bx = W - 22  # botao de minimizar para a bandeja
        c.create_rectangle(bx, 22, bx + 14, 38, outline="#5a544c", width=1, tags="status")
        c.create_line(bx + 3, 30, bx + 11, 30, fill=FG2, tags="status")
        xr = W - 30
        for title, sub, pct, right in reversed(blocks):
            xl = xr - BLOCK_W
            col = self.seg_color(pct * 100)
            c.create_text(xl, 7, text=title, anchor="nw", fill=FG2, font=self.f_small, tags="status")
            c.create_text(xr, 6, text=right, anchor="ne", fill=col if pct >= 0.7 else "#d9d3ca", font=self.f_b, tags="status")
            c.create_rectangle(xl, 27, xr, 34, fill=TRACK, width=0, tags="status")
            if pct:
                c.create_rectangle(xl, 27, xl + (xr - xl) * min(pct, 1), 34, fill=col, width=0, tags="status")
            c.create_text(xl, 39, text=self.fit(sub, self.f_small, BLOCK_W), anchor="nw", fill=FG3, font=self.f_small, tags="status")
            xr = xl - 16
        x0 = self.sx + self.scw + 14
        limit = xr - 4  # texto do meio vai ate o primeiro bloco de uso
        if self.joke_line:
            return self.draw_bar_joke(x0, limit)
        # linha 1: projeto (ou fichas das sessoes) + estado
        y1 = 19
        sessions = w.get("sessions") or []
        x = x0
        live = self.state not in ("idle", "asleep")
        c.create_oval(x, y1 - 4, x + 9, y1 + 5, outline=ORANGE, fill=ORANGE if live else "", tags="status")
        x += 16
        if len(sessions) > 1:
            for s in sessions:
                col = {"busy": ORANGE, "wait": "#f0b35c", "done": "#7bc47f"}.get(s["st"], "#6b645b")
                if x + 40 > limit:
                    break
                c.create_rectangle(x, y1 - 2, x + 5, y1 + 3, fill=col, width=0, tags="status")
                tid = c.create_text(x + 9, y1, text=s["name"], anchor="w", fill=self.proj_color(s["name"]), font=self.f_mono_s, tags="status")
                x = c.bbox(tid)[2] + 10
        else:
            pname = w.get("project", "Claude")
            tid = c.create_text(x, y1, text=self.fit(pname, self.f_b, 180), anchor="w", fill=self.proj_color(pname), font=self.f_b, tags="status")
            x = c.bbox(tid)[2] + 8
        lab = label if label is not None else (tr("limit.status") if self.limit_claude else state_label(self.state))
        if lab:
            c.create_text(x, y1, text=self.fit("· " + lab, self.f_status, limit - x), anchor="w", fill=FG, font=self.f_status, tags="status")
        # tarefas (celulas) no fim da regiao do meio
        t = w.get("tasks")
        task_w = 0
        if t and t.get("total"):
            cells = min(t["total"], 10)
            filled = round(t["done"] / t["total"] * cells)
            txt = "%d/%d" % (t["done"], t["total"])
            tx = limit
            c.create_text(tx, 40, text=txt, anchor="e", fill=FG2, font=self.f_mono_s, tags="status")
            tx -= self.f_mono_s.measure(txt) + 8
            for k in range(cells - 1, -1, -1):
                col = ORANGE if k < filled else ("#f2b49f" if k == filled and t["done"] < t["total"] else "#3a3530")
                c.create_rectangle(tx - 6, 36, tx, 44, fill=col, width=0, tags="status")
                tx -= 8
            task_w = limit - tx + 6
        # linha 2: acao atual / fala / fonte
        y2 = 40
        action = w.get("action") or ""
        text = action or self.quip
        hint = self.login_hint()
        jl = self.joke_line
        if jl:  # piada: nome de quem fala na cor dele + texto
            who, col = ("Claude:", ORANGE) if jl[0] == "claude" else ("Codex:", CX_BLUE)
            tid = c.create_text(x0 + 16, y2, text=who, anchor="w", fill=col, font=self.f_mono, tags="status")
            xx = c.bbox(tid)[2] + 6
            c.create_text(xx, y2, text=self.fit(jl[1], self.f_mono, limit - xx - task_w), anchor="w", fill=FG, font=self.f_mono, tags="status")
        elif hint:
            c.create_text(x0 + 16, y2, text=self.fit(hint, self.f_mono, limit - x0 - 16 - task_w), anchor="w", fill="#f0b35c", font=self.f_mono, tags="status")
        elif text:
            c.create_text(x0 + 16, y2, text=self.fit(text, self.f_mono, limit - x0 - 16 - task_w), anchor="w", fill=FG2, font=self.f_mono, tags="status")
        else:
            src = self.source_text()
            c.create_text(x0 + 16, y2, text=self.fit(src, self.f_small, limit - x0 - 16 - task_w), anchor="w", fill=FG3, font=self.f_small, tags="status")

    def draw_bar_joke(self, x0, limit):
        """Piada na barra: usa as duas linhas do meio. Nome de quem fala na cor dele, texto quebrado em ate 2 linhas."""
        c = self.c
        who, text = self.joke_line
        name, col = ("Claude:", ORANGE) if who == "claude" else ("Codex:", CX_BLUE)
        y1, y2 = 19, 40
        tid = c.create_text(x0, y1, text=name, anchor="w", fill=col, font=self.f_mono, tags="status")
        xs = c.bbox(tid)[2] + 6
        words, lines, cur, avail = text.split(), [], "", limit - xs
        for wd in words:
            cand = (cur + " " + wd).strip()
            if self.f_mono.measure(cand) <= avail or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur, avail = wd, limit - x0
        lines.append(cur)
        if len(lines) > 2:
            lines = [lines[0], " ".join(lines[1:])]
        for i, ln in enumerate(lines[:2]):
            if i == 0:
                c.create_text(xs, y1, text=self.fit(ln, self.f_mono, limit - xs), anchor="w", fill=FG, font=self.f_mono, tags="status")
            else:
                c.create_text(x0, y2, text=self.fit(ln, self.f_mono, limit - x0), anchor="w", fill=FG, font=self.f_mono, tags="status")

    def draw_status(self, label=None):
        if self.mode == "bar":
            self.draw_bar_info(label)
            dy = (self.bar_hh() - BAR_H) / 2.0
            if dy and not self.mini:
                self.c.move("status", 0, dy)
            return self.draw_codex()
        c = self.c
        c.delete("status")
        y = self.status_y + 9
        live = self.state not in ("idle", "asleep")
        c.create_oval(PAD + 2, y - 4, PAD + 11, y + 5, outline=ORANGE, fill=ORANGE if live else "", width=2 if False else 1, tags="status")
        c.create_text(PAD + 19, y, text="Claude", anchor="w", fill=FG, font=self.f_b, tags="status")
        x_label = PAD + 19 + self.f_b.measure("Claude") + 7
        # uso (da direita para a esquerda)
        segs = self.usage_segments()
        x = self.card_w - PAD - 2
        for name, pct, rst, real in reversed(segs):
            txt_r = self.short_dur(rst)
            parts = [(name, self.f_use, FG3), (" %.0f%%%s" % (pct, "" if real else "~"), self.f_useb, "#d9d3ca"), ((" " + txt_r) if txt_r else "", self.f_use, FG3)]
            total_w = sum(f.measure(t) for t, f, _ in parts)
            x0 = x - total_w
            xx = x0
            for t, f, col in parts:
                if t:
                    c.create_text(xx, y - 2, text=t, anchor="w", fill=self.seg_color(pct) if f is self.f_useb and pct >= 70 else col, font=f, tags="status")
                xx += f.measure(t)
            c.create_rectangle(x0, y + 7, x, y + 9, fill=TRACK, width=0, tags="status")
            c.create_rectangle(x0, y + 7, x0 + (x - x0) * min(pct, 100) / 100.0, y + 9, fill=self.seg_color(pct), width=0, tags="status")
            x = x0 - 8
        lab = label if label is not None else (tr("limit.status") if self.limit_claude else state_label(self.state))
        hint = self.login_hint()
        if hint:
            lab = hint
        maxw = x - 6 - x_label
        while lab and self.f_status.measure(lab) > maxw:
            lab = lab[:-1]
        c.create_text(x_label, y, text=lab, anchor="w", fill="#f0b35c" if hint else FG2, font=self.f_status, tags="status")
        self.draw_codex()

    # ---------- painel de uso expandido ----------
    def panel_rows(self):
        now = datetime.now(timezone.utc)
        rows = []
        if not self.claude_on:
            return rows, tr("u.limits"), []
        w5 = cb.window_of(self.data, "five_hour")
        if w5:
            pct, rst = w5[0] / 100.0, w5[1]
            sub = cb.reset_text(rst, now, "session") if rst and rst > now else tr("u.no_active")
            rows.append((tr("u.session"), sub, pct, tr("u.used", w5[0])))
        elif self.local:
            L = self.local
            pct = min(L["used"] / L["limit"], 1.0)
            sub = cb.reset_text(L["reset"], now, "session") if L["active"] and L["reset"] else tr("u.no_active")
            rows.append((tr("u.session"), sub, pct, tr("u.used_est", pct * 100)))
        head = tr("u.limits")
        weeks = []
        specs = (("seven_day", tr("u.all_models")), ("seven_day_sonnet", tr("u.sonnet_only")),
                 ("seven_day_opus", tr("u.opus_only")), ("seven_day_oauth_apps", tr("u.apps")))
        for key, label in specs:
            w = cb.window_of(self.data, key)
            if w:
                sub = cb.reset_text(w[1], now, "week", force_day=True) if w[1] else ""
                weeks.append((label, sub, w[0] / 100.0, tr("u.used", w[0])))
        if not weeks and self.local:
            lim = max(int(self.cfg.get("week_limit") or 0), 1)
            pct = min(self.local["week"] / lim, 1.0)
            weeks.append((tr("u.all_models"), tr("u.est_tokens", cb.fmt_tok(self.local["week"])), pct, tr("u.used_est", pct * 100)))
        return rows, head, weeks

    def panel_height(self):
        rows, head, weeks = self.panel_rows()
        return 6 + 46 * len(rows) + 24 + 46 * len(weeks) + 22

    def draw_panel(self):
        c = self.c
        rows, head, weeks = self.panel_rows()
        y = self.status_y + 30 + self.cx_height()
        pw = CARD_W if self.mode == "bar" else self.card_w  # na barra o painel tem sempre a largura original
        ox = (self.win_w - CARD_W) if self.mode == "bar" else 0  # na barra o painel fica sob o uso, a direita
        c.create_line(PAD + ox, y - 4, pw - PAD + ox, y - 4, fill="#3a3530", tags="card")

        def row(y, label, sub, pct, right):
            c.create_text(PAD + ox, y + 4, text=label, anchor="nw", fill=FG, font=self.f_row, tags="card")
            c.create_text(PAD + ox, y + 24, text=sub, anchor="nw", fill=FG3, font=self.f_small, tags="card")
            bx0, bx1 = (ox + 152, pw - 90 + ox) if pw >= 330 else (ox + 112, pw - 82 + ox)
            c.create_rectangle(bx0, y + 15, bx1, y + 22, fill=BLUE_TRACK, width=0, tags="card")
            if pct:
                c.create_rectangle(bx0, y + 15, bx0 + (bx1 - bx0) * min(pct, 1), y + 22, fill=self.seg_color(pct * 100), width=0, tags="card")
            c.create_text(pw - PAD + ox, y + 12, text=right, anchor="ne", fill=FG2, font=self.f_row, tags="card")

        for r in rows:
            row(y, *r)
            y += 46
        c.create_text(PAD + ox, y + 4, text=head, anchor="nw", fill=FG, font=self.f_head, tags="card")
        y += 24
        for r in weeks:
            row(y, *r)
            y += 46
        src = self.source_text(seconds=True)
        c.create_text(PAD + ox, y + 2, text=src, anchor="nw", fill=FG3, font=self.f_small, tags="card")

    # ---------- dados ----------
    USAGE_KEYS = ("five_hour", "seven_day", "seven_day_sonnet", "seven_day_opus", "seven_day_oauth_apps")

    def remember_usage(self, data):
        """Guarda o ultimo valor real da API (so as janelas de uso) para sobreviver a falhas e reinicios."""
        keep = {k: data[k] for k in self.USAGE_KEYS if isinstance(data.get(k), dict)}
        self.cfg["last_usage"] = {"data": keep, "at": time.time()}  # gravado em disco pela thread principal (after_usage)

    def load_cached_usage(self):
        lu = self.cfg.get("last_usage")
        if not isinstance(lu, dict) or not isinstance(lu.get("data"), dict):
            return
        now = datetime.now(timezone.utc)
        ok = False
        for key in ("five_hour", "seven_day"):
            w = cb.window_of(lu["data"], key)
            if w and w[1] and w[1] > now:
                ok = True
        if ok:
            self.data = lu["data"]
            self.api_time = datetime.fromtimestamp(lu.get("at", time.time()))
            self.status = "cached"
            self.last_api = float(lu.get("at", 0))  # nao consulta a API de novo antes do intervalo

    def auto_calibrate(self):
        """Com a API disponivel, ajusta os limites da estimativa local para que ela fique coerente com o valor real."""
        L = self.local
        w5, w7 = cb.window_of(self.data, "five_hour"), cb.window_of(self.data, "seven_day")
        if L and w5 and w5[0] >= 5 and L["used"] > 0:
            self.cfg["limit"] = int(L["used"] / (w5[0] / 100.0))
        if L and w7 and w7[0] >= 3 and L["week"] > 0:
            self.cfg["week_limit"] = int(L["week"] / (w7[0] / 100.0))

    def source_text(self, seconds=False):
        if self.data:
            tm = self.api_time.strftime("%H:%M:%S" if seconds else "%H:%M") if self.api_time else ""
            st = "" if self.status == "cached" else self.status
            s = tr("u.src_api", tm) if not self.status else tr("u.src_last", t=tm, s=st).rstrip(" \u00b7")
        else:
            s = tr("u.src_est", self.status or tr("u.waiting"))
        if self.plan:
            s += tr("u.plan", self.plan)
        return s

    def refresh_usage(self, force=False):
        if self.usage_busy:
            if time.time() - self.busy_since < 120:
                return
            log_error("usage_busy preso >120s: liberando")  # consulta travada (rede/disco): destrava
        self.usage_busy, self.busy_since = True, time.time()
        threading.Thread(target=self.work_usage, args=(force,), daemon=True).start()

    def work_usage(self, force):
        try:
            self._work_usage(force)
        except Exception as ex:  # noqa: BLE001  qualquer falha inesperada nao pode travar as proximas consultas
            log_error("work_usage")
            self.status = str(ex)[:60]
            self.last_api = time.time() - USAGE_POLL + 60
        finally:
            self.usage_busy = False
        try:
            self.root.after(0, self.after_usage)
        except (tk.TclError, RuntimeError):
            pass

    def window_expired(self):
        """True se a janela de 5 h guardada ja passou do horario de reset (dado velho: precisa consultar de novo)."""
        try:
            ra = ((self.data or {}).get("five_hour") or {}).get("resets_at")
            return bool(ra and cb.parse_ts(ra) < datetime.now(timezone.utc))
        except (ValueError, TypeError):
            return False

    def _work_usage(self, force):
        self.claude_on_new = claude_logged_in()
        self.codex_on_new = bool(self.cfg.get("codex", True)) and codex_logged_in()
        if self.codex_on_new:
            try:
                self.codex, self.cx_read_at = cx_read(), time.time()
            except Exception:  # noqa: BLE001
                pass
        try:
            self.local = cb.local_estimate(int(self.cfg["limit"])) if self.claude_on_new else None
            self.err = ""
        except Exception as ex:  # noqa: BLE001
            self.err = str(ex)
        now = time.time()
        if self.claude_on_new and now >= self.api_backoff and now - self.last_api >= (30 if (force or self.window_expired()) else USAGE_POLL):
            self.last_api = now
            try:
                data, status, plan = cb.fetch_api()
            except Exception as ex:  # noqa: BLE001
                data, status, plan = None, str(ex), self.plan
            self.plan = plan or self.plan
            if data:
                self.data, self.status, self.api_time = data, "", datetime.now()
                self.remember_usage(data)
                self.auto_calibrate()
            else:
                # falhou (429, rede, token): mantem o ULTIMO valor real da API em vez de uma estimativa ruim
                self.status = status
                if status.startswith("API 429"):
                    self.api_backoff = now + 150  # 429 aqui e intermitente (Retry-After vem 0): tenta de novo em 2,5 min, nao em 10
                else:
                    self.last_api = now - USAGE_POLL + 60  # token expirado/rede: tenta de novo em 1 min (nao e 429)

    def after_usage(self):
        self.wallet_update()
        self.save()
        self.draw_limit_signs()
        if (self.claude_on_new, self.codex_on_new) != (self.claude_on, self.codex_on):
            self.claude_on, self.codex_on = self.claude_on_new, self.codex_on_new
            self.relayout()  # login/logout detectado: mostra/esconde as linhas
            return
        self.draw_status()
        if self.cfg["expanded"]:
            self.draw_card()

    # ---------- token-coins, pilha e itens ----------
    def wallet_update(self):
        """Soma o uso novo da sessao de 5 h de cada IA na carteira (1 moeda a cada 100% acumulado)."""
        got = {}
        try:
            if self.claude_on and self.data:
                w5 = (self.data or {}).get("five_hour") or {}
                if w5.get("resets_at") and w5.get("utilization") is not None:
                    n = coins.accrue(self.cfg, "claude", float(w5["utilization"]), cb.parse_ts(w5["resets_at"]).timestamp())
                    if n:
                        got["claude"] = n
            if self.codex_on and self.codex and self.codex.get("p"):
                cp = self.codex["p"]
                n = coins.accrue(self.cfg, "codex", cp.get("pct"), cp.get("resets"))
                if n:
                    got["codex"] = n
        except (ValueError, TypeError, KeyError):
            return
        if got:
            self.save()
            for tool, n in got.items():
                self.coin_drop(tool, n)

    def pile_geom(self):
        """(y_do_chao, tamanho_do_pixel) da pilha de moedas."""
        X, Y, s, u = self.act_geo()
        return Y(156), max(1, round(self.sch / 52.0))

    def pile_x(self, tool, width_px):
        if tool == "claude":
            return self.sx + 6
        return self.sx + self.scw - width_px - 6

    def toggle_pile(self):
        self.cfg["show_pile"] = bool(self.pile_var.get())
        self.save()
        self.draw_pile()

    def draw_pile(self):
        """Pilha de moedas em pixel art no chao (uma por IA). A cor muda por faixa: bronze, prata, ouro, esmeralda, diamante."""
        c = self.c
        c.delete("pile")
        if (self.mode == "card" and self.cfg["compact"]) or not self.cfg.get("show_pile", True):
            return
        gy, u = self.pile_geom()
        for tool, on in (("claude", self.claude_on and not self.limit_claude),
                         ("codex", self.codex_on and self.bd_visible() and not self.limit_codex)):
            n_all = coins.wallet(self.cfg, tool)["coins"]
            if not on or n_all <= 0:
                continue
            pal = coins.coin_palette(n_all)
            px, w, h = coins.pile_layout(n_all, 7 if tool == "claude" else 13)
            x0 = self.pile_x(tool, w * u)
            y0 = gy - (h - 1) * u  # a penultima linha encosta no chao; a ultima fica "na frente"
            for (x, y, run, ch) in px:
                c.create_rectangle(x0 + x * u, y0 + y * u, x0 + (x + run) * u, y0 + (y + 1) * u,
                                   fill=pal[ch], width=0, tags="pile")
            c.create_text(x0 + w * u / 2.0, y0 - 2, text="x%d" % n_all, anchor="s", fill=pal["F"],
                          font=self.f_tiny, tags="pile")
        self.stack()

    def coin_drop(self, tool, n):
        """Moeda nova cai do alto e entra na pilha (e um aviso rapido)."""
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        visible = (tool == "claude" and not self.limit_claude) or (tool == "codex" and self.bd_visible() and not self.limit_codex)
        if visible and self.cfg.get("show_pile", True):
            gy, u = self.pile_geom()
            pal = coins.coin_palette(coins.wallet(self.cfg, tool)["coins"])
            _, w, _ = coins.pile_layout(coins.wallet(self.cfg, tool)["coins"], 7 if tool == "claude" else 13)
            x = self.pile_x(tool, w * u) + w * u / 2.0
            for k in range(min(n, 3)):
                pr = Prop.grid(self, coins.FLAT_ROWS, {kk: v for kk, v in pal.items()}, u)
                self.parts_add(pr, x - 3 * u, self.sy_ - 6 * u, 0, self.sch * 0.55, self.sch * 0.9, 0.55, delay=k * 0.3)
        self.root.after(700 + 300 * min(n, 3), self.draw_pile)
        if tool == "claude":
            self.quip = "+%d token-coin!" % n
            self.draw_bubble()
            self.root.after(3500, lambda: (setattr(self, "quip", ""), self.draw_bubble()))

    def draw_shop_btn(self):
        """Botaozinho da loja (bolsa de moedas) no canto da cena."""
        c = self.c
        c.delete("shopbtn")
        self.shop_rect = None
        if (self.mode == "card" and self.cfg["compact"]) or self.sch < 20:
            return
        u = 2 if self.sch >= 60 else 1
        coin = [".KKKK.", "KYYYYK", "KYGGYK", "KYGYYK", "KYYYYK", ".KKKK."]
        pal = {"K": "#5a3a1a", "Y": "#f2c230", "G": "#fff0a0"}
        pad = 2 * u
        bw, bh = 6 * u + 2 * pad, 6 * u + 2 * pad
        x0, y0 = self.sx + 5, self.sy_ + 5
        c.create_rectangle(x0 + 1, y0 + 2, x0 + bw + 1, y0 + bh + 2, fill="#000000", stipple="gray50", width=0, tags="shopbtn")
        c.create_rectangle(x0, y0, x0 + bw, y0 + bh, fill="#3b2c1c", outline="#d9a441", width=1, tags="shopbtn")
        c.create_line(x0 + 1, y0 + 1, x0 + bw - 1, y0 + 1, fill="#6b4f2e", tags="shopbtn")
        self.shop_geo = (x0 + pad, y0 + pad, u)
        self.draw_shop_coin(1.0, True)
        self.shop_rect = (x0, y0, x0 + bw, y0 + bh)
        if not getattr(self, "shop_spin_job", None):
            self.shop_spin_job = self.root.after(random.randint(4000, 9000), self.shop_spin)

    def draw_shop_coin(self, f, heads):
        """Moeda do botao; f = largura relativa (1 = de frente, ~0 = de lado) para o giro."""
        c = self.c
        c.delete("shopcoin")
        gx, gy, u = self.shop_geo
        cx, w = gx + 3 * u, max(1.0, 6 * u * f)
        rows = (4, 6, 6, 6, 6, 4)
        for j, n in enumerate(rows):
            ww = max(1.0, w * n / 6)
            x1, x2 = cx - ww / 2, cx + ww / 2
            y1, y2 = gy + j * u, gy + (j + 1) * u
            c.create_rectangle(x1, y1, x2, y2, fill="#5a3a1a", width=0, tags=("shopcoin", "shopbtn"))
            if ww > 2:
                c.create_rectangle(x1 + 1, y1, x2 - 1, y2, fill="#f2c230", width=0, tags=("shopcoin", "shopbtn"))
        if w > 2.5 * u:  # emblema: cara = brilho, coroa = marca escura
            col = "#fff0a0" if heads else "#b8860b"
            ew = w * (2 / 6 if heads else 3 / 6)
            c.create_rectangle(cx - ew / 2, gy + 2 * u, cx + ew / 2, gy + 4 * u, fill=col, width=0, tags=("shopcoin", "shopbtn"))
        elif w > 1.5 * u:
            c.create_rectangle(cx - 0.5, gy + u, cx + 0.5, gy + 5 * u, fill="#b8860b", width=0, tags=("shopcoin", "shopbtn"))
        if not self.shop:
            c.tag_raise("shopbtn")

    def shop_spin(self, step=0):
        """Giro eventual da moeda (cara -> coroa -> cara) para chamar a atencao para a loja."""
        self.shop_spin_job = None
        try:
            if not self.shop_rect or not self.root.winfo_exists():
                return
            seq = [1, .7, .35, .08, .35, .7, 1, .7, .35, .08, .35, .7, 1]
            if step >= len(seq):
                self.draw_shop_coin(1.0, True)
                self.shop_spin_job = self.root.after(random.randint(8000, 16000), self.shop_spin)
                return
            self.draw_shop_coin(seq[step], step < 4 or step >= 10)
            self.shop_spin_job = self.root.after(70, self.shop_spin, step + 1)
        except tk.TclError:
            pass

    def draw_extras(self):
        self.draw_pile()
        self.draw_shop_btn()

    def _worn_draw(self, rects, tags):
        c = self.c
        left, top, right, bottom = self.sx, self.sy_, self.sx + self.scw, self.sy_ + self.sch
        for (x, y, w, h, col) in rects:
            x0, y0, x1, y1 = max(x, left), max(y, top), min(x + w, right), min(y + h, bottom)
            if x1 - x0 >= 0.5 and y1 - y0 >= 0.5:
                c.create_rectangle(round(x0), round(y0), max(round(x0) + 1, round(x1)), max(round(y0) + 1, round(y1)),
                                   fill=col, width=0, tags=tags)

    def draw_worn_claude(self, spr, s, ox, oy, flip):
        """Itens da loja vestidos pelo Claude (por cima do sprite, sem mudar a cor dele)."""
        items = coins.worn_items(self.cfg, "claude")
        if not items:
            return
        X = lambda v: ox + ((spr.vw - (v - spr.vx)) if flip else (v - spr.vx)) * s
        Y = lambda v: oy + (v - spr.vy) * s
        for it in items:
            self._worn_draw(coins.item_rects(it, X(97.5), Y(it["y"]), s, flip=flip), ("char", "wornc"))

    def draw_worn_buddy(self):
        items = coins.worn_items(self.cfg, "codex")
        self.c.delete("bdworn")
        if not items or not getattr(self, "bd_geo", None):
            return
        bx, top, sc, spr = self.bd_geo
        X = lambda v: bx + (spr.vw - (v - spr.vx)) * sc
        Y = lambda v: top + (v - spr.vy) * sc
        for it in items:
            self._worn_draw(coins.item_rects(it, X(97.5), Y(it["y"]), sc, flip=True, tool="codex"), ("buddy", "bdworn"))

    def wallet_changed(self):
        """Depois de comprar/vestir: redesenha a pilha e os itens nos mascotes."""
        self.draw_pile()
        if self.cur_name:
            self.show(self.cur_name, self.flip)
        if self.bd_visible():
            self.bd_show(self.bd_name or "idle")

    @staticmethod
    def _full(pct):
        return pct is not None and pct >= 99.5

    def limit_flags(self):
        """(claude_no_limite, codex_no_limite): alguma janela viva em 100%."""
        cl = False
        if self.claude_on and self.data:
            now = datetime.now(timezone.utc)
            for key in ("five_hour", "seven_day"):
                w = cb.window_of(self.data, key)
                if w and w[1] and w[1] > now and self._full(w[0]):
                    cl = True
        cx = False
        if self.codex_on and self.codex:
            for key in ("p", "s"):
                w = self.codex.get(key)
                if w and w.get("resets") and w["resets"] > time.time() and self._full(w.get("pct")):
                    cx = True
        return cl, cx

    def draw_limit_signs(self):
        """Placa 'volto logo' ao lado de cada IA que chegou a 100% do limite (e o mascote dorme, exausto)."""
        c = self.c
        c.delete("lsign")
        cl, cx = self.limit_flags()
        changed = (cl, cx) != (self.limit_claude, self.limit_codex)
        self.limit_claude, self.limit_codex = cl, cx
        if changed:
            if self.state in ("idle", "asleep") and not self.walk_job and not self.joke_on:
                self.show_state(self.state)
            if self.bd_visible():
                self.bd_stop()
                self.bd_show(self.bd_pick())
        if not (cl or cx) or (self.mode == "card" and self.cfg["compact"]):
            return
        X, Y, s, u = self.act_geo()
        fs = max(7, round(self.cw * 0.085))
        font = tkfont.Font(family="Consolas", size=-fs, weight="bold")
        small = tkfont.Font(family="Consolas", size=-max(6, fs - 2))
        label = tr("limit.sign")
        bw = max(font.measure(label), small.measure(tr("limit.by", "Claude"))) + 14
        bh = fs + max(6, fs - 2) + 12
        gy = Y(156)
        cord = max(8, round(self.cw * 0.2))

        def sign(cx_mid, who):
            """So a placa (preta, letras brancas, cordinha em triangulo presa a um prego): o mascote saiu de cena."""
            x = max(self.sx + 3, min(cx_mid - bw / 2, self.sx + self.scw - bw - 3))
            top = gy - bh - round(self.cw * 0.18)
            apex = (x + bw / 2, top - cord)
            for px in (x + 4, x + bw - 4):
                c.create_line(px, top, apex[0], apex[1], fill="#2b2b30", width=1, tags=("lsign", "fxhigh"))
            c.create_oval(apex[0] - 2, apex[1] - 2, apex[0] + 2, apex[1] + 2, fill="#bdbdc4", width=0, tags=("lsign", "fxhigh"))
            c.create_rectangle(x, top, x + bw, top + bh, fill="#17171b", outline="#000000", width=1, tags=("lsign", "fxhigh"))
            for px in (x + 4, x + bw - 4):
                c.create_oval(px - 1, top + 2, px + 1, top + 4, fill="#4a4a52", width=0, tags=("lsign", "fxhigh"))
            c.create_text(x + bw / 2, top + 6 + fs / 2, text=label, font=font, fill="#ffffff", tags=("lsign", "fxhigh"))
            c.create_text(x + bw / 2, top + bh - 4 - max(6, fs - 2) / 2, text=tr("limit.by", who), font=small, fill="#9a9aa6", tags=("lsign", "fxhigh"))

        if cl:
            sign(X(97.5), "Claude")
        if cx and self.bd_visible():
            bx, w = self.bd_geom()
            sign(bx + w / 2, "Codex")
        self.stack()

    def relayout(self):
        """Recalcula altura (linha do Codex entra/sai) e redesenha."""
        self.joke_abort()
        self.parts_clear()
        for hid in list(self.helpers):  # ajudantes sao recriados no novo layout
            self.remove_helper(hid)
        self.helper_slots, self.helper_zone, self.helper_sig = {}, 0, None
        self.bd_stop()
        self.set_layout()
        self.cancel_walk()
        self.height = self.base_h
        r = self.root
        self.c.configure(width=self.win_w, height=self.height)
        r.geometry("%dx%d+%d+%d" % (self.win_w, self.height, r.winfo_x(), r.winfo_y()))
        self.c.delete("all")
        self._line2 = None
        self.draw_backdrop()
        self.show_state(self.state)
        self.draw_card()
        self.draw_bubble()
        self.buddy_sync()
        self.draw_extras()

    def toggle_codex(self):
        self.cfg["codex"] = self.cx_var.get()
        self.codex_on = bool(self.cfg["codex"]) and codex_logged_in()
        if self.codex_on and not self.codex:
            try:
                self.codex = cx_read()
            except Exception:  # noqa: BLE001
                pass
        self.save()
        self.relayout()

    # ---------- Codex: linha azul embaixo da do Claude ----------
    # ---------- parceiro do Codex dentro da cena (mesmo mascote, preto de olhos azuis) ----------
    def cx_zone(self):
        """Espaco extra na cena (so na barra) para o parceiro do Codex ao lado do mascote."""
        return round(72 * self.bar_scale()) if (self.codex_on and self.mode == "bar") else 0

    @property
    def mini(self):
        """Barra pequena (escala < 0.8): uma linha por IA, so nome + 5h/7d (texto e barras compactos)."""
        return self.mode == "bar" and self.bar_u < 0.8

    def bar_min_w(self):
        """Largura minima da janela da barra (sem a cena)."""
        return (96 + 2 * (MINI_W + 12) + 40) if self.mini else (140 + 2 * BLOCK_W + 46)

    def bar_scale(self):
        """Fator de ampliacao da cena na barra: 1 sem Codex; com Codex, altura total das duas linhas."""
        if self.mode != "bar":
            return 1.0
        return (self.bar_hh() + self.cx_height() - 8) / (BAR_H - 8)

    def bar_hh(self):
        """Altura da linha do Claude na barra (cresce com o redimensionamento)."""
        return round(BAR_H * self.bar_u) if self.mode == "bar" else BAR_H

    def bd_visible(self):
        return bool(self.codex_on and not (self.mode != "bar" and self.cfg["compact"]))

    def bd_geom(self):
        if self.mode == "bar":
            return self.sx + self.carea_w + 4, self.cw
        w = self.cw * 0.9
        return self.sx + self.scw - w - 4, w

    def bsprite(self, name):
        s = self.bsprites.get(name)
        if s is None:
            path = ASSETS / (name + ".svg")
            if not path.exists():
                name, path = "idle", ASSETS / "idle.svg"
            s = self.bsprites[name] = Sprite(path, CX_RECOLOR)
        return s

    def bd_stop(self):
        if self.bd_job:
            try:
                self.root.after_cancel(self.bd_job)
            except tk.TclError:
                pass
            self.bd_job = None
        self.c.delete("bdworn")
        if self.bd_ms:
            self.bd_ms.stop()
            self.bd_ms = None

    def bd_show(self, name):
        self.bd_stop()
        if not self.bd_visible():
            return
        self.bd_name = name
        spr = self.bsprite(name)
        x, w = self.bd_geom()
        bottom = self.cy0 + self.ctop + self.cw * spr.vh / spr.vw  # pes na mesma linha do chao do Claude
        top = bottom - w * spr.vh / spr.vw
        self.bd_geo = (x, top, w / spr.vw, spr)
        self.bd_ms = MiniSprite(self, spr, "bdsp")
        self.bd_ms.build(x, top, w, layer="buddy", flip=True)  # olha para o Claude (a esquerda)
        self.draw_worn_buddy()
        if self.limit_codex:
            self.c.move("buddy", -5000, 0)
        self.stack()
        if name in BD_IDLE:
            self.bd_job = self.root.after(int(spr.duration * 1000 * random.choice((1, 2))), self.bd_next_idle)

    def bd_next_idle(self):
        self.bd_job = None
        if not self.bd_lock and self.bd_want == "idle":
            self.bd_show(random.choice([n for n in BD_IDLE if n != self.bd_name]))

    def bd_pick(self):
        return {"writing": "writing", "asleep": "asleep"}.get(self.bd_want) or random.choice(BD_IDLE)

    def bd_desired(self):
        if self.cx_working():
            return "writing"
        if self.limit_codex:
            return "asleep"
        m = (self.codex or {}).get("mtime")
        return "idle" if (m and time.time() - m < 600) else "asleep"

    def bd_transient(self, name):
        """Toca uma animacao curta (ex.: pronto, oi) e volta ao estado normal."""
        if not self.bd_visible():
            return
        self.bd_lock = True
        self.bd_show(name)
        dur = self.bsprite(name).duration

        def back():
            self.bd_lock = False
            self.bd_show(self.bd_pick())

        self.root.after(int(dur * 1000) + 150, back)

    def bd_update(self):
        if not self.bd_visible():
            if self.bd_ms:
                self.bd_stop()
            return
        if self.bd_lock:
            return
        want = self.bd_desired()
        if want == self.bd_want and self.bd_ms:
            return
        prev, self.bd_want = self.bd_want, want
        if prev == "writing" and want != "writing":
            self.bd_transient("done")  # Codex terminou: comemora e o Claude reage
            self.react(tr("q.codex_done"))
        else:
            self.bd_show(self.bd_pick())

    def buddy_sync(self):
        self.bd_stop()
        self.bd_lock, self.bd_want = False, None
        self.bd_update()

    def react(self, text):
        """Claude acena e fala algo (sem atrapalhar quando esta trabalhando ou andando)."""
        if self.state not in ("idle", "asleep") or self.walk_job or self.quip:
            return
        dur = self.sprite("greeting").duration
        self.show("greeting")
        self.quip = text
        self.draw_bubble()
        self.root.after(int(dur * 1000) + 200, self.after_poke)

    def meet(self):
        """Claude anda ate o parceiro e os dois se cumprimentam."""
        if (self.state != "idle" or self.walk_job or self.quip or self.cx_working() or self.joke_on
                or not self.bd_visible() or self.bd_lock):
            return
        self.quip = "..."
        self.walk_to(MAX_X)
        ms = abs(MAX_X - self.x) / WALK_SPEED * 1000
        self.root.after(int(ms) + 300, self.meet_hi)

    def meet_hi(self):
        if self.state != "idle" or self.x != MAX_X:
            self.quip = ""
            return
        self.quip = random.choice(i18n.meet_quips())
        self.hearts_between()
        self.show("greeting")
        self.draw_bubble()
        self.bd_transient("greeting")
        dur = self.sprite("greeting").duration

        def end():
            self.quip = ""
            self.draw_bubble()
            if self.state in ("idle", "asleep") and not self.walk_job:
                self.show_state(self.state)
            self.last_walk = time.time()

        self.root.after(int(dur * 1000) + 200, end)

    def cx_height(self):
        if not self.codex_on:
            return 0
        return round(CX_H_BAR * self.bar_u) if self.mode == "bar" else CX_H_CARD

    def cx_y0(self):
        if self.mode == "bar":
            return self.bar_hh()
        return 36 if self.cfg["compact"] else self.card_base_h

    def cx_state(self):
        cx = self.codex or {}
        now = time.time()
        state, state_at = cx.get("state"), cx.get("state_at", 0)
        mtime = cx.get("mtime") or 0
        if state == "working" and now - state_at < 1800:
            return state
        if state in ("done", "idle") and mtime <= state_at + 5:
            return "done" if state == "done" and now - state_at < 300 else "idle"
        return "active" if now - mtime < 30 else "idle"

    def cx_working(self):
        return self.cx_state() in ("working", "active")

    def codex_view(self):
        cx = self.codex or {}
        now_t = time.time()
        nowdt = datetime.now(timezone.utc)
        blocks = []
        for key in ("p", "s"):
            w = cx.get(key)
            if not w:
                continue
            mins = w["minutes"]
            weekly = mins >= 1440
            short = ("%dd" % round(mins / 1440)) if weekly else ("%dh" % round(mins / 60))
            title = tr("cx.week" if weekly else "cx.session", short)
            live = bool(w["resets"] and w["resets"] > now_t)
            pct = min(w["pct"], 100.0) if live else 0.0
            if live:
                rst = cb.round_min(datetime.fromtimestamp(w["resets"], timezone.utc))
                sub = cb.reset_text(rst, nowdt, "week" if weekly else "session", force_day=weekly)
                dur = self.short_dur(cb.fmt_dur(rst - nowdt))
            else:
                sub, dur = tr("u.no_window"), ""
            blocks.append(dict(short=short, title=title, sub=sub, pct=pct / 100.0, right=tr("u.used", pct),
                               pct_txt="%.0f%%" % pct, dur=dur, reset=w["resets"] if live else None))
        if not blocks:
            blocks = [dict(short="5h", title=tr("u.session5"), sub=tr("cx.nodata"), pct=0.0, right="--", pct_txt="--", dur=""),
                      dict(short="7d", title=tr("u.week7"), sub="", pct=0.0, right="--", pct_txt="--", dur="")]
        m = cx.get("mtime")
        info = tr("cx.lastuse", datetime.fromtimestamp(m).strftime(tr("d.fmt"))) if m else tr("cx.nosessions")
        return blocks, self.cx_working(), info

    def draw_codex(self):
        c = self.c
        c.delete("cx")
        if not self.codex_on:
            return
        W, y0, h = self.win_w, self.cx_y0(), self.cx_height()
        blocks, working, info = self.codex_view()
        c.create_line(self.sx + self.scw + 8 if self.mode == "bar" else 10, y0, W - 10, y0, fill="#34302b", tags="cx")
        if self.limit_codex:
            lab = tr("limit.status")  # 100%: mensagem fixa de ferias
        elif working:
            lab = tr("cx.working")
        elif self.bd_desired() == "asleep":
            lab = state_label("asleep") or tr("cx.idle")  # mesmo texto do Claude quando dorme
        else:
            lab = tr("cx.idle")
        if self.mode == "bar" and self.mini:
            mb = [(b["short"], b["pct"], b["pct_txt"], b["dur"]) for b in blocks]
            self.draw_mini_row("cx", y0, h, "Codex", CX_HI, (CX_BLUE, CX_BLUE if working else ""), lab, mb, CX_HI,
                               lambda pc: CX_BLUE, CX_TRACK)
            return
        if self.mode == "bar":
            xr = W - 30
            for b in reversed(blocks):
                xl = xr - BLOCK_W
                c.create_text(xl, y0 + 5, text=b["title"], anchor="nw", fill=FG2, font=self.f_small, tags="cx")
                c.create_text(xr, y0 + 4, text=b["right"], anchor="ne", fill=CX_HI if b["pct"] >= 0.7 else "#d9d3ca", font=self.f_b, tags="cx")
                c.create_rectangle(xl, y0 + 25, xr, y0 + 32, fill=CX_TRACK, width=0, tags="cx")
                if b["pct"]:
                    c.create_rectangle(xl, y0 + 25, xl + (xr - xl) * min(b["pct"], 1), y0 + 32, fill=CX_BLUE, width=0, tags="cx")
                c.create_text(xl, y0 + 37, text=self.fit(b["sub"], self.f_small, BLOCK_W), anchor="nw", fill=FG3, font=self.f_small, tags="cx")
                xr = xl - 16
            x0 = self.sx + self.scw + 14
            limit = xr - 4
            y1 = y0 + 17
            c.create_oval(x0, y1 - 4, x0 + 9, y1 + 5, outline=CX_BLUE, fill=CX_BLUE if working else "", tags="cx")
            tid = c.create_text(x0 + 16, y1, text="Codex", anchor="w", fill=CX_HI, font=self.f_b, tags="cx")
            x = c.bbox(tid)[2] + 8
            c.create_text(x, y1, text=self.fit("· " + lab, self.f_status, limit - x), anchor="w", fill=FG, font=self.f_status, tags="cx")
            c.create_text(x0 + 16, y0 + 38, text=self.fit(info, self.f_small, limit - x0 - 16), anchor="w", fill=FG3, font=self.f_small, tags="cx")
        else:
            yc = y0 + h // 2
            c.create_oval(PAD + 2, yc - 4, PAD + 11, yc + 5, outline=CX_BLUE, fill=CX_BLUE if working else "", tags="cx")
            tid = c.create_text(PAD + 19, yc, text="Codex", anchor="w", fill=CX_HI, font=self.f_b, tags="cx")
            x_label = c.bbox(tid)[2] + 7
            x = self.card_w - PAD - 2
            for b in reversed(blocks):
                parts = [(b["short"], self.f_use, FG3), (" " + b["pct_txt"], self.f_useb, "#d9d3ca"),
                         ((" " + b["dur"]) if b["dur"] else "", self.f_use, FG3)]
                x0 = x - sum(f.measure(t) for t, f, _ in parts)
                xx = x0
                for t, f, col in parts:
                    if t:
                        c.create_text(xx, yc - 2, text=t, anchor="w", fill=col, font=f, tags="cx")
                    xx += f.measure(t)
                c.create_rectangle(x0, yc + 7, x, yc + 9, fill=CX_TRACK, width=0, tags="cx")
                c.create_rectangle(x0, yc + 7, x0 + (x - x0) * b["pct"], yc + 9, fill=CX_BLUE, width=0, tags="cx")
                x = x0 - 8
            c.create_text(x_label, yc, text=self.fit(lab, self.f_status, x - 6 - x_label), anchor="w", fill=FG2, font=self.f_status, tags="cx")
        if self.mode == "bar":
            dy = (h - CX_H_BAR) / 2.0
            if dy:
                c.move("cx", 0, dy)

    def cx_refresh_async(self):
        if self.cx_busy or not self.codex_on:
            return
        self.cx_busy = True

        def work():
            try:
                self.codex, self.cx_read_at = cx_read(), time.time()
            except Exception:  # noqa: BLE001
                pass
            self.cx_busy = False
            try:
                self.root.after(0, self.draw_codex)
            except (tk.TclError, RuntimeError):
                pass

        threading.Thread(target=work, daemon=True).start()

    def tick_cx(self):
        self.cx_t += 1
        try:
            if self.codex_on:
                if self.cx_t % 20 == 0 or (self.cx_working() and time.time() - self.cx_read_at > 15):
                    self.cx_refresh_async()
                if self.cx_t % 4 == 0 or self.bd_ms is None:
                    self.bd_update()
        except (tk.TclError, AttributeError, TypeError):
            pass
        except Exception:  # noqa: BLE001
            log_error("tick_cx")
        if self.cx_t % 20 == 0:
            try:
                self.wallet_update()
            except Exception:  # noqa: BLE001
                log_error("wallet")
        self.root.after(450, self.tick_cx)

    def poll(self):
        def work():
            try:
                self.watcher.scan()
            except Exception:  # noqa: BLE001
                pass
            try:
                self.root.after(0, self.apply_watch)
            except (tk.TclError, RuntimeError):
                pass

        threading.Thread(target=work, daemon=True).start()
        self.root.after(2000, self.poll)

    def apply_watch(self):
        old = self.w
        self.w = dict(self.watcher.result)
        if self.watcher.big_window and not self.cfg.get("ctx_big"):  # janela de 1M detectada: lembra
            self.cfg["ctx_big"] = True
            self.save()
        s = self.w["state"]
        if s != self.state:
            self.set_state(s)
        hs = self.w.get("helpers") or []
        sig = tuple((h["id"], h["state"]) for h in hs)
        if sig != self.helper_sig:
            self.helper_sig = sig
            self.sync_helpers(hs)
        if (old.get("project"), old.get("sessions"), old.get("tasks")) != (self.w.get("project"), self.w.get("sessions"), self.w.get("tasks")):
            self.draw_top()
        if old.get("action") != self.w.get("action") or old.get("busy") != self.w.get("busy"):
            self.draw_bubble()

    # ---------- timers ----------
    def publish_windows_widget(self):
        # The optional Windows provider reads this allowlisted local snapshot.
        if not (CFG_DIR / "windows-widget.enabled").is_file():
            return

        now = time.time()
        claude_state = self.w.get("state")
        if claude_state == "waiting-for-you":
            claude_state = "waiting"
        elif claude_state not in ("done", "error"):
            claude_state = "working" if self.w.get("busy") else "idle"
        if not self.claude_on or claude_state in ("waiting", "working", "error"):
            self.widget_claude_done_at = 0
        elif claude_state == "done":
            self.widget_claude_done_at = now
        elif now - self.widget_claude_done_at < 300:
            claude_state = "done"

        claude_resets = {}
        if self.claude_on:
            for label, key in (("5h", "five_hour"), ("7d", "seven_day")):
                window = cb.window_of(self.data, key)
                reset = window[1] if window else None
                if not window and label == "5h" and self.local and self.local["active"]:
                    reset = self.local["reset"]
                if reset and reset.timestamp() > now:
                    claude_resets[label] = int(reset.timestamp())
        codex_blocks = self.codex_view()[0] if self.codex_on else []
        snapshot = {
            "updated": int(now),
            "claude": {
                "state": claude_state if self.claude_on else "offline",
                "usage": "  ".join(
                    f"{label} {'' if live else '~'}{pct:.0f}%"
                    for label, pct, _, live in self.usage_segments()
                ),
                "resets": claude_resets,
            },
            "codex": {
                "state": self.cx_state() if self.codex_on else "offline",
                "usage": "  ".join(
                    f"{block['short']} {block['pct_txt']}"
                    for block in codex_blocks if block["pct_txt"] != "--"
                ),
                "resets": {
                    block["short"]: int(block["reset"]) for block in codex_blocks if block.get("reset")
                },
            },
        }
        temp = WIDGET_SNAPSHOT.with_suffix(".tmp")
        try:
            temp.write_text(json.dumps(snapshot), encoding="utf-8")
            temp.replace(WIDGET_SNAPSHOT)
        except OSError:
            # The Windows app can briefly hold the previous snapshot open.
            pass

    @ticker(1000)
    def tick_1s(self):
        self.publish_windows_widget()
        if (self.state == "idle" and not self.walk_job and not self.quip and not self.w.get("action") and not self.joke_on
                and time.time() - self.last_walk >= WANDER_MS / 1000 and not self.cfg["compact"] and not self.limit_claude):
            to = round(MIN_X + random.random() * (MAX_X - MIN_X))
            if abs(to - self.x) < 45:
                to = MIN_X if self.x > (MIN_X + MAX_X) / 2 else MAX_X
            self.walk_to(to)

    @ticker(12000)
    def tick_gag(self):
        if (self.cfg["gags"] and self.state in (("idle", "asleep") if self.limit_claude else ("idle",)) and not self.walk_job
                and not self.quip and not self.joke_on and not self.w.get("action") and not self.cfg["compact"]):
            if self.limit_claude:
                pass  # o mascote saiu de cena: so a placa fica
            elif self.bd_visible() and random.random() < 0.3:
                self.meet()
            elif random.random() < 0.35:
                self.play_gag(manual=False)
            elif random.random() < 0.25:
                self.quip = random.choice([tr("q.limit1"), tr("q.limit2"), tr("q.limit3")] if self.limit_claude else i18n.quips())
                self.draw_bubble()

                def clear():
                    self.quip = ""
                    self.draw_bubble()

                self.root.after(4000, clear)

    @ticker(30000)
    def tick_minute(self):
        # cada passo isolado: a consulta do consumo roda mesmo que a cena/bandeja falhe
        try:
            self.refresh_usage()
        except Exception:  # noqa: BLE001
            log_error("refresh_usage")
        try:
            if self.hour_override is None:
                self.refresh_scene()
        except Exception:  # noqa: BLE001
            log_error("refresh_scene")
        try:
            self.update_tray_tip()
        except Exception:  # noqa: BLE001
            log_error("update_tray_tip")


def single_instance(wait=0):
    """Uma unica instancia: se ja existe, pede para ela aparecer (via arquivo-sinal) e sai.
    Com wait>0 (reinicio apos atualizar) espera ate esse tempo a instancia antiga fechar."""
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    deadline = time.time() + wait
    while True:
        handle = k32.CreateMutexW(None, False, "Local\\ClaudePetSingleton")
        if ctypes.get_last_error() != 183:  # 183 = ERROR_ALREADY_EXISTS
            return handle
        if time.time() >= deadline:
            break
        k32.CloseHandle(handle)
        time.sleep(0.4)
    try:
        CFG_DIR.mkdir(parents=True, exist_ok=True)
        SHOW_FLAG.write_text("1")
    except OSError:
        pass
    return None


if __name__ == "__main__":
    _mutex = single_instance(wait=15 if "--restart" in sys.argv else 0)
    if _mutex is not None:
        Pet().root.mainloop()
