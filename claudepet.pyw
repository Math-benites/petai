"""PETAI: mini pilulas de uso (Claude Code e Codex) com o mascote animado, sempre no topo. Somente biblioteca padrao.

Cada pilula mostra o mascote (que reage ao que a ferramenta esta fazendo) e, para a sessao de 5 h e para a semana,
o tempo que falta para o reset + o consumo, com uma bolinha (verde ate 60%, amarela acima de 60%, vermelha acima de 80%).

Arte e animacoes: pet-assets/*.svg (projeto claude-desktop-pet, Harriszed; ver pet-assets/NOTICE.md:
a arte NAO esta sob a licenca MIT e o personagem pertence a Anthropic. Uso pessoal local apenas).
O mascote do Claude reage lendo os transcripts em ~/.claude/projects (sem hooks); o do Codex, lendo ~/.codex.
Uso: API de uso do Claude Code (token do ~/.claude) com fallback para estimativa local (marcada com ~);
Codex: ultimo limite gravado nos rollouts (~/.codex/sessions).
"""
import json
import os
import random
import re
import sqlite3
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import claudebar as cb  # noqa: E402  (fetch_api/local_estimate/window_of)
import i18n  # noqa: E402  (textos traduzidos: ingles por padrao)
from i18n import t as tr  # noqa: E402
import minipill  # noqa: E402  (a pilula: mascote + consumo)
import tray  # noqa: E402  (icone na bandeja do Windows, so ctypes)
import updater  # noqa: E402  (atualizacao automatica a partir do repositorio)

ASSETS = HERE / "pet-assets"
PROJ = cb.PROJ
CFG_DIR = cb.CFG_DIR
CFG = CFG_DIR / "claudepet.json"
USAGE_POLL = 300  # s entre consultas a API de uso (ela devolve 429 se for consultada com mais frequencia)

CODEX_DIR = Path(os.environ.get("CODEX_HOME") or (cb.HOME / ".codex"))
CODEX_SESS = CODEX_DIR / "sessions"
# o parceiro do Codex e o mesmo mascote, so que azul com olhos pretos (corpo laranja -> azul; o olho ja e preto)
CX_RECOLOR = {"#DD775B": "#3b9cff", "#B8613F": "#2a7bd6"}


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


def cx_rollout_tail(path):
    try:
        with Path(path).open("rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 262144))
            return fh.read().decode("utf-8", "ignore").splitlines()
    except OSError:
        return []


def cx_rollout_turn(lines):
    states = {"task_started": "working", "task_complete": "done", "turn_aborted": "idle"}
    for line in reversed(lines):
        if not any(name in line for name in states):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "event_msg":
            state = states.get((event.get("payload") or {}).get("type"))
            if state:
                return state, event.get("timestamp")
    return None, None


def cx_helpers(now):
    """Vínculos do SQLite identificam os subagentes; o rollout indica o estado do turno."""
    helpers, finished = [], set()
    dbs = sorted(CODEX_DIR.glob("state_*.sqlite"), key=lambda p: p.name, reverse=True)
    if not dbs:
        return helpers, finished
    cutoff = int(now) - 1800
    try:
        con = sqlite3.connect(dbs[0].resolve().as_uri() + "?mode=ro", uri=True, timeout=0.25)
        try:
            rows = con.execute("""
                SELECT child.id, child.rollout_path, edge.status, child.archived
                FROM thread_spawn_edges AS edge
                JOIN threads AS child ON child.id = edge.child_thread_id
                WHERE CASE WHEN child.updated_at > 100000000000
                           THEN child.updated_at / 1000 ELSE child.updated_at END >= ?
            """, (cutoff,)).fetchall()
        finally:
            con.close()
    except (OSError, sqlite3.Error, ValueError):
        return helpers, finished

    for agent, path, status, archived in rows:
        state, _ = cx_rollout_turn(cx_rollout_tail(path))
        if state == "done":
            finished.add(agent)
        elif state == "working" and status == "open" and not archived:
            helpers.append(dict(id=agent, state="thinking"))
    return helpers, finished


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
    helpers, finished = cx_helpers(now)
    res = {"p": None, "s": None, "mtime": mt, "state": state, "state_at": state_at,
           "helpers": helpers, "helpers_finished": finished}
    for index, (file_time, f) in enumerate(files):
        lines = cx_rollout_tail(f)
        if index == 0 and state != "working" and now - file_time < 300 and file_time > state_at:
            state, ts = cx_rollout_turn(lines)
            if state:
                try:
                    event_time = datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
                except (TypeError, ValueError, AttributeError):
                    event_time = file_time
                if event_time > state_at and now - event_time < 300:
                    res.update(state=state, state_at=event_time)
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

IDLE_VARIANTS = {"idle": 6, "idle-look-around": 2, "idle-breathe": 2, "laptop": 1}  # o padrao domina
JOKE_EVERY = (40, 110)  # segundos entre uma piada/fala e outra (so com o mascote parado)
LAPTOP_COOLDOWN = 300  # notebook no idle: no maximo uma vez a cada 5 min
HELPER_ANIMATIONS = (
    "helper-salute", "helper-rally", "helper-lookout", "walking",
    "idle-breathe", "idle-look-around", "thinking", "idle",
)
HELPER_COLORS = (
    "#FF936D", "#6BD6AE", "#76B9FF", "#EAA2F2", "#FFCD67", "#FF83A0",
    "#A591FF", "#C1E96C", "#69DBE5", "#E9AC76", "#EBEDFB", "#79AA89",
    "#F07171", "#7290DD", "#D5A4A2", "#CAB0FF", "#FFE29D", "#63ADB3",
)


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


class Watcher:
    TAIL = 262144

    def __init__(self):
        self.cache = {}
        self.big_window = False  # True quando algum contexto passou de 200k tokens => janela de 1M
        self.result = dict(state="asleep", action="", project="Claude", tasks=None, sessions=[], busy=False)

    def helpers_for(self, f, now, active, finished):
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
            agent_id = e.name[:-6]
            if age > 120 and agent_id not in active:
                continue
            meta = {}
            try:
                with open(e.path[:-6] + ".meta.json", "r", encoding="utf-8") as fh:
                    meta = json.load(fh)
            except (OSError, ValueError):
                pass
            if meta.get("finished") is True:
                finished.add(agent_id)
                continue
            if age > 120:
                continue
            info = self.analyze(Path(e.path), st, sub=True)
            state = info["state"] if info["kind"] == "tool" else "thinking"
            out.append(dict(id=agent_id, state=state, age=age,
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
        active = {h["id"] for h in self.result.get("helpers", ())}
        finished = set()
        for x in recs:
            if x["age"] < 900:
                helpers.extend(self.helpers_for(x["path"], now, active, finished))
        finished.intersection_update(active)
        r = dict(state="idle" if recs else "asleep", action="", project="Claude", tasks=None, sessions=[], busy=False,
                 helpers=helpers, helpers_finished=finished)
        if recs:
            pick = next((x for x in recs if x["st"] in ("busy", "wait")), None) or next((x for x in recs if x["st"] == "done"), None) or recs[0]
            r.update(state=pick["state"], action=pick["action"], project=pick["name"], tasks=pick["tasks"],
                     busy=pick["st"] == "busy")
            recent = [x for x in recs if x["age"] < 300]
            if len(recent) > 1:
                r["sessions"] = [dict(id=x["id"], name=x["name"], st=x["st"]) for x in recent[:5]]
        self.result = r
        return r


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
    """Anota excecoes inesperadas em %APPDATA%/ClaudeBar/error.log (pythonw nao mostra console)."""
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




class ClaudeSrc:
    """Fonte de dados da pilula do Claude Code."""
    key, prefix = "claude", "pill_"

    def __init__(self, app):
        self.app = app

    def segs(self):
        return self.app.claude_segments()

    def sprite_name(self):
        return self.app.claude_sprite_name()

    def sprite(self, name):
        return self.app.sprite(name)

    def speech(self):
        return self.app.joke_text("claude")

    def squad_speech(self):
        return self.app.squad_joke_text("claude")

    def helpers(self):
        """Sub-agentes ativos (mini agents) a desenhar ao lado do mascote."""
        return list((self.app.w or {}).get("helpers") or [])

    def helper_sprite(self, slot):
        return self.app.helper_sprite(slot)


class CodexSrc:
    """Fonte de dados da pilula do Codex (mascote azul com olhos pretos)."""
    key, prefix = "codex", "cx_pill_"

    def __init__(self, app):
        self.app = app

    def segs(self):
        return self.app.codex_segments()

    def sprite_name(self):
        return self.app.codex_sprite_name()

    def speech(self):
        return self.app.joke_text("codex")

    def sprite(self, name):
        return self.app.sprite(name, CX_RECOLOR)

    def helpers(self):
        return (self.app.codex or {}).get("helpers", [])

    def finished_helpers(self):
        return (self.app.codex or {}).get("helpers_finished", set())

    def helper_sprite(self, slot):
        return self.app.helper_sprite(slot)

    def squad_speech(self):
        return self.app.squad_joke_text("codex")


class Pet:
    USAGE_KEYS = ("five_hour", "seven_day", "seven_day_sonnet", "seven_day_opus", "seven_day_oauth_apps")

    def __init__(self):
        self.cfg = dict(topmost=True, limit=0, week_limit=1900000, auto_update=True, ctx_big=False, codex=True,
                        pill_size="s", pill_reset=True)
        try:
            self.cfg.update(json.loads(CFG.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        i18n.set_lang()
        self.root = tk.Tk()
        self.root.withdraw()  # a janela raiz nunca aparece: so as pilulas
        self.sw, self.sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        try:
            import ctypes
            gm = ctypes.windll.user32.GetSystemMetrics
            self.vx, self.vy, self.vw, self.vh = gm(76), gm(77), gm(78), gm(79)
            if self.vw <= 0:
                raise ValueError
        except Exception:  # noqa: BLE001
            self.vx, self.vy, self.vw, self.vh = 0, 0, self.sw, self.sh
        self.hidden = False
        self.pills = {}
        self.sprites = {}
        self.watcher = Watcher()
        self.watcher.big_window = bool(self.cfg.get("ctx_big"))
        self.version = updater.local_version(HERE)
        self.update_busy = False
        self.w = self.watcher.result
        self.idle_name, self.idle_until, self.laptop_ok = "idle", 0.0, 0.0
        self.joke, self.next_joke = None, time.time() + 20   # joke: {"steps": [(quem, texto, anim)], "i", "until"}
        self.squad_jokes = {}
        self.claude_on = self.claude_on_new = claude_logged_in()
        self.codex_on = self.codex_on_new = bool(self.cfg.get("codex", True)) and codex_logged_in()
        self.codex, self.cx_busy, self.cx_read_at = None, False, 0.0
        if self.codex_on:
            try:
                self.codex, self.cx_read_at = cx_read(), time.time()
            except Exception:  # noqa: BLE001
                self.codex = None
        # uso do Claude
        self.data, self.status, self.plan, self.api_time = None, "", "", None
        self.local = None
        self.last_api = 0.0
        self.api_backoff = 0.0
        self.usage_busy = False
        self.busy_since = 0.0
        self.err = ""
        self.load_cached_usage()
        try:
            UPDATED_FLAG.unlink()  # aviso de "atualizado" da versao com barra: nao ha mais onde mostrar
        except OSError:
            pass

        self.setup_tray()
        self.ensure_pills()
        self.refresh_usage()
        self.poll()
        self.root.after(1000, self.tick_codex)
        self.root.after(30000, self.tick_minute)
        self.root.after(20000, self.update_loop)

    # ---------- util ----------
    def sprite(self, name, recolor=None):
        if not (ASSETS / (name + ".svg")).exists():
            name = "idle"
        k = (name, tuple(sorted(recolor.items())) if recolor else ())
        s = self.sprites.get(k)
        if s is None:
            s = self.sprites[k] = Sprite(ASSETS / (name + ".svg"), recolor)
        return s

    def helper_sprite(self, slot):
        name = HELPER_ANIMATIONS[slot % len(HELPER_ANIMATIONS)]
        color = HELPER_COLORS[slot % len(HELPER_COLORS)]
        return self.sprite(name, {"#DD775B": color, "#B8613F": color})

    def save(self):
        try:
            CFG_DIR.mkdir(parents=True, exist_ok=True)
            CFG.write_text(json.dumps(self.cfg), encoding="utf-8")
        except OSError:
            pass

    # ---------- pilulas ----------
    def ensure_pills(self):
        """Pilula do Claude sempre; a do Codex so se o Codex estiver logado (e ligado)."""
        if "claude" not in self.pills:
            self.pills["claude"] = minipill.MiniPill(self, MiniSprite, tr, ClaudeSrc(self))
        want_cx = bool(self.cfg.get("codex", True)) and self.codex_on
        if want_cx and "codex" not in self.pills:
            self.pills["codex"] = minipill.MiniPill(self, MiniSprite, tr, CodexSrc(self))
        elif not want_cx and "codex" in self.pills:
            self.pills.pop("codex").close()
        if self.hidden:
            for p in self.pills.values():
                p.win.withdraw()

    def refresh_pills(self):
        for p in self.pills.values():
            p.refresh(force=True)

    def arrange_pills(self):
        """A pilula do Codex sai da frente quando a do Claude cresce (mini agents) e volta quando ela encolhe."""
        cl, cx = self.pills.get("claude"), self.pills.get("codex")
        if cl and cx:
            cx.avoid(cl)

    def extend_menu(self, menu):
        """Itens comuns do menu de botao direito das pilulas (tamanho e tempo de reset ficam na propria pilula)."""
        menu.add_separator()
        menu.add_command(label=tr("m.joke"), command=self.tell_joke)
        gag_var = tk.BooleanVar(value=bool(self.cfg.get("gags", True)))
        menu.add_checkbutton(label=tr("m.gags"), variable=gag_var, command=lambda: self.toggle_gags(gag_var.get()))
        menu.add_command(label=tr("m.refresh"), command=lambda: self.refresh_usage(True))
        cx_var = tk.BooleanVar(value=bool(self.cfg.get("codex", True)))
        menu.add_checkbutton(label=tr("m.codex"), variable=cx_var, command=lambda: self.toggle_codex(cx_var.get()))
        upd_var = tk.BooleanVar(value=bool(self.cfg.get("auto_update", True)))
        menu.add_checkbutton(label=tr("m.autoupdate"), variable=upd_var, command=lambda: self.toggle_auto_update(upd_var.get()))
        menu.add_command(label=tr("m.check_update"), command=lambda: self.check_updates_async(manual=True))
        menu.add_command(label=tr("m.rollback"), command=self.rollback_update)
        menu.add_command(label=tr("m.version", self.version), state="disabled")
        menu.add_separator()
        menu.add_command(label=tr("m.minimize"), command=self.hide_to_tray)
        menu.add_command(label=tr("m.quit"), command=self.quit)

    def toggle_gags(self, on):
        self.cfg["gags"] = bool(on)
        if not on:
            self.joke = None
        self.save()

    def toggle_codex(self, on):
        self.cfg["codex"] = bool(on)
        self.codex_on = bool(on) and codex_logged_in()
        if self.codex_on and self.codex is None:
            self.cx_refresh_async()
        self.save()
        self.ensure_pills()

    def toggle_auto_update(self, on):
        self.cfg["auto_update"] = bool(on)
        self.save()

    # ---------- bandeja do sistema (ao lado do volume) ----------
    CMD_TOGGLE, CMD_AUTOSTART, CMD_UPDATE, CMD_QUIT = 1, 5, 6, 9

    def setup_tray(self):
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
            self.show_pills()
        self.root.after(250, self.poll_tray)

    def on_tray_cmd(self, cid):
        if cid == self.CMD_TOGGLE:
            self.toggle_visibility()
        elif cid == self.CMD_AUTOSTART:
            set_autostart(not autostart_enabled())
        elif cid == self.CMD_UPDATE:
            self.check_updates_async(manual=True)
        elif cid == self.CMD_QUIT:
            self.quit()

    def hide_to_tray(self):
        if not self.tray:  # sem icone na bandeja nao ha como voltar: nao oculta
            return
        self.hidden = True
        for p in self.pills.values():
            p.win.withdraw()

    def show_pills(self):
        self.hidden = False
        for p in self.pills.values():
            p.win.deiconify()
            p.win.lift()

    def toggle_visibility(self):
        if self.hidden:
            self.show_pills()
        else:
            self.hide_to_tray()

    def update_tray_tip(self):
        if not self.tray:
            return
        parts = ["PETAI"]
        for name, pct, _, real in self.claude_segments():
            parts.append("Claude %s %.0f%%%s" % (name, pct, "" if real else "~"))
        for name, pct, _, real in self.codex_segments():
            parts.append("Codex %s %.0f%%%s" % (name, pct, "" if real else "~"))
        self.tray.set_tooltip(" · ".join(parts))

    # ---------- atualizacao automatica ----------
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
            self.restart_app()
        elif manual:
            from tkinter import messagebox
            msg = {"uptodate": tr("upd.uptodate", self.version),
                   "dev": tr("upd.dev", ver),
                   "available": tr("upd.available", ver),
                   "error": tr("upd.error", err)}.get(st, st)
            messagebox.showinfo("PETAI", msg)

    def rollback_update(self):
        from tkinter import messagebox
        if updater.rollback(HERE):
            messagebox.showinfo("PETAI", tr("upd.rolled"))
            self.restart_app()
        else:
            messagebox.showinfo("PETAI", tr("upd.none"))

    def restart_app(self):
        """Salva, abre uma nova instancia (que espera esta fechar) e encerra. As pilulas voltam no mesmo lugar."""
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

    def quit(self):
        self.save()
        if getattr(self, "tray", None):
            self.tray.stop()
        self.root.destroy()

    # ---------- estado do mascote ----------
    def limit_claude(self):
        w5 = cb.window_of(self.data, "five_hour") if self.data else None
        return bool(w5 and w5[0] >= 100 and w5[1] and w5[1] > datetime.now(timezone.utc))

    def claude_sprite_name(self):
        if self.limit_claude():
            return "asleep"  # 100% do limite: exausto
        s = self.w.get("state", "asleep")
        if s == "idle":
            now = time.time()
            anim = self.joke_step(now, "claude")
            if anim:
                self.idle_until = 0.0
                return anim
            if now >= self.idle_until:  # padrao na maior parte do tempo; variacoes de vez em quando, 1 loop cada
                if self.idle_name != "idle":
                    self.idle_name = "idle"
                else:
                    opts = [(n, wt) for n, wt in IDLE_VARIANTS.items() if n != "laptop" or now >= self.laptop_ok]
                    pick = random.random() * sum(wt for _, wt in opts)
                    for n, wt in opts:
                        if pick < wt:
                            self.idle_name = n
                            break
                        pick -= wt
                    if self.idle_name == "laptop":
                        self.laptop_ok = now + LAPTOP_COOLDOWN
                loops = 1 + random.randint(0, 1) if self.idle_name == "idle" else 1
                self.idle_until = now + self.sprite(self.idle_name).duration * loops
            return self.idle_name
        self.idle_until = 0.0
        if self.joke and any(st[0] == "claude" for st in self.joke["steps"]):
            self.joke = None   # Claude ocupado: a piada em que ele fala acaba
        return s

    def gag_anim(self, a):
        """Nome do sprite de uma fala: o proprio nome (magic, juggle...) ou gag-<nome>; senao idle."""
        for n in (a, "gag-" + a):
            if (ASSETS / (n + ".svg")).exists():
                return n
        return "idle"

    def step_secs(self, anim):
        return min(max(self.sprite(anim).duration, 4.5), 9.0)

    def awake(self, key):
        """Acordado = em atividade recente e parado (sem trabalho em andamento). Dormindo, ele nao fala."""
        if key == "claude":
            return bool(self.claude_on and self.w.get("state") == "idle" and not self.w.get("helpers")
                        and not self.limit_claude())
        cx = self.codex or {}
        m = cx.get("mtime")
        return bool(self.codex_on and "codex" in self.pills and self.cx_state() in ("idle", "done") and not self.codex_limit()
                    and not cx.get("helpers") and m and time.time() - m < 600)

    def joke_step(self, now, key):
        """Animacao de 'key' no passo atual da piada/fala (None = nenhuma). A pilula mostra o texto num balao (joke_text).
        Piada solo: so quem esta acordado. Dueto Claude x Codex: so quando os dois estao acordados."""
        j = self.joke
        if j:
            if not all(self.awake(k) for k in {st[0] for st in j["steps"]}):  # alguem dormiu ou foi trabalhar: acabou
                self.joke, self.next_joke = None, now + random.uniform(*JOKE_EVERY)
                return None
            if now >= j["until"]:
                j["i"] += 1
                if j["i"] >= len(j["steps"]):
                    self.joke, self.next_joke = None, now + random.uniform(*JOKE_EVERY)
                    return None
                j["until"] = now + self.step_secs(self.gag_anim(j["steps"][j["i"]][2]))
            who, _text, anim = j["steps"][j["i"]]
            return self.gag_anim(anim) if who == key else None
        if not self.cfg.get("gags", True) or now < self.next_joke or not self.awake(key):
            return None
        duos, jokes, quips = i18n.jokes_duo(), i18n.jokes_solo(), i18n.quips()
        if duos and self.awake("claude") and self.awake("codex") and random.random() < 0.5:
            a, b = random.sample(["claude", "codex"], 2)
            roles = {"A": a, "B": b}
            steps = [(roles.get(r, r), txt, an) for r, txt, an in random.choice(duos)]
        elif jokes and (random.random() < 0.75 or not quips):
            steps = [(key, txt, an) for txt, an in random.choice(jokes)]
        elif quips:
            steps = [(key, random.choice(quips), random.choice(["idle-look-around", "greeting"]))]
        else:
            return None
        self.joke = dict(steps=steps, i=0, until=now + self.step_secs(self.gag_anim(steps[0][2])))
        return self.gag_anim(steps[0][2]) if steps[0][0] == key else None

    def joke_text(self, key):
        j = self.joke
        if not j or j["i"] >= len(j["steps"]):
            return None
        who, text, _an = j["steps"][j["i"]]
        return text if who == key and self.awake(key) else None

    def squad_joke_text(self, key):
        state = self.w if key == "claude" else (self.codex or {})
        limited = self.limit_claude if key == "claude" else self.codex_limit
        if not self.cfg.get("gags", True) or not state.get("helpers") or limited():
            self.squad_jokes.pop(key, None)
            return None
        now = time.monotonic()
        text, until, next_at = self.squad_jokes.get(key, (None, 0, 0))
        if now >= next_at:
            quips = i18n.squad_quips()
            options = [quip for quip in quips if quip != text] or quips
            text = random.choice(options) if options else None
            until = now + 4.5
            self.squad_jokes[key] = (text, until, now + random.uniform(*JOKE_EVERY))
        return text if now < until else None

    def tell_joke(self):
        self.joke, self.next_joke = None, 0.0
        self.squad_jokes.clear()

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

    def codex_limit(self):
        p = (self.codex or {}).get("p")
        return bool(p and p["pct"] >= 100 and p.get("resets") and p["resets"] > time.time())

    def codex_sprite_name(self):
        st = self.cx_state()
        if st in ("working", "active"):
            return "writing"
        if self.codex_limit():
            return "asleep"
        cx = self.codex or {}
        if st == "done" and time.time() - cx.get("state_at", 0) < 10:
            return "done"
        m = cx.get("mtime")
        if m and time.time() - m < 600:
            return self.joke_step(time.time(), "codex") or "idle"
        return "asleep"

    # ---------- uso ----------
    def claude_segments(self):
        """[(nome, pct, reset_datetime_utc|None, real)] da sessao de 5 h e da semana (7d) do Claude Code."""
        now = datetime.now(timezone.utc)
        segs = []
        if not self.claude_on:
            return segs
        w5 = cb.window_of(self.data, "five_hour")
        w7 = cb.window_of(self.data, "seven_day")
        if w5:
            live = bool(w5[1] and w5[1] > now)
            segs.append(("5h", w5[0] if live else 0, w5[1] if live else None, True))
        elif self.local:
            L = self.local
            pct = min(L["used"] / L["limit"], 1.0) * 100
            segs.append(("5h", pct, L["reset"] if L["active"] and L["reset"] and L["reset"] > now else None, False))
        if w7:
            segs.append(("7d", w7[0], w7[1] if w7[1] and w7[1] > now else None, True))
        elif self.local:
            lim = max(int(self.cfg.get("week_limit") or 0), 1)
            segs.append(("7d", min(self.local["week"] / lim, 1.0) * 100, None, False))
        return segs

    def codex_segments(self):
        if not self.codex_on or not self.codex:
            return []
        now = time.time()
        segs = []
        for key in ("p", "s"):
            w = self.codex.get(key)
            if not w:
                continue
            live = bool(w["resets"] and w["resets"] > now)
            pct = min(w["pct"], 100.0) if live else 0.0
            segs.append(("7d" if w["minutes"] >= 1440 else "5h", pct,
                         datetime.fromtimestamp(w["resets"], timezone.utc) if live else None, True))
        return segs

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
                    self.api_backoff = now + 150  # 429 aqui e intermitente (Retry-After vem 0): tenta de novo em 2,5 min
                else:
                    self.last_api = now - USAGE_POLL + 60  # token expirado/rede: tenta de novo em 1 min (nao e 429)

    def after_usage(self):
        self.claude_on, self.codex_on = self.claude_on_new, self.codex_on_new
        self.save()
        self.ensure_pills()
        self.update_tray_tip()

    # ---------- Codex ----------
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

        threading.Thread(target=work, daemon=True).start()

    @ticker(4000)
    def tick_codex(self):
        if self.codex_on and time.time() - self.cx_read_at > (8 if self.cx_state() in ("working", "active") else 25):
            self.cx_refresh_async()

    # ---------- transcripts do Claude Code ----------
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
        self.w = dict(self.watcher.result)
        pill = self.pills.get("claude")
        if pill and self.w.get("helpers_finished"):
            pill.launch_flare(self.w["helpers_finished"])
        if self.watcher.big_window and not self.cfg.get("ctx_big"):  # janela de 1M detectada: lembra
            self.cfg["ctx_big"] = True
            self.save()

    @ticker(30000)
    def tick_minute(self):
        try:
            self.refresh_usage()
        except Exception:  # noqa: BLE001
            log_error("refresh_usage")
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
