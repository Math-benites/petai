"""Gera animações de idle e de subagentes em pixel art em pet-assets/.

    python tools/build_idle_animations.py

Mesmo formato dos outros SVGs (frames .cm-frame-N com keyframes em %), na mesma grade do corpo do mascote:
1 celula = 85/16 unidades do viewBox; o corpo ocupa as colunas 9..24 e as linhas 31..46. Os adereços ficam acima
da cabeca (linhas 12..30) para caberem na folga que a mini pill reserva em cima do mascote.
"""
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
U = 85 / 16
X0, Y0 = 55 - 9 * U, 70 - 31 * U
NC, NR = 45, 49

FILL = {
    "O": "var(--cm-color, #DD775B)", "D": "var(--cm-shade, #B8613F)", "K": "var(--cm-ink, #000000)",
    "W": "#FFFFFF", "Y": "#F5C84B", "P": "#8A5CF6", "p": "#5B33B8", "R": "#E5484D", "B": "#4DA3FF",
    "C": "#BFE7FF", "G": "#8C8B8B", "S": "#FF9DB5", "T": "#E8E2D6", "N": "#7A4B2A",
}


def blank():
    return [["."] * NC for _ in range(NR)]


def put(g, c, r, ch):
    if 0 <= r < NR and 0 <= c < NC:
        g[r][c] = ch


def rect(g, c, r, w, h, ch):
    for j in range(r, r + h):
        for i in range(c, c + w):
            put(g, i, j, ch)


def star(g, c, r, ch="Y", big=False):
    for dc, dr in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)):
        put(g, c + dc, r + dr, ch)
    if big:
        for dc, dr in ((-2, 0), (2, 0), (0, -2), (0, 2)):
            put(g, c + dc, r + dr, ch)


def dot(g, c, r, ch="Y"):
    put(g, c, r, ch)


def body(g, dy=0, eyes="open", left="down", right="down"):
    rect(g, 9, 31 + dy, 16, 12 - dy, "O")
    for c in (9, 13, 19, 23):
        rect(g, c, 43, 2, 4, "O")
    ey = 33 + dy
    for ex in (11, 21):
        if eyes == "open":
            rect(g, ex, ey, 2, 2, "K")
        elif eyes == "closed":
            rect(g, ex, ey + 1, 2, 1, "K")
        elif eyes == "happy":
            rect(g, ex, ey, 2, 1, "K")
            put(g, ex - 1, ey + 1, "K")
            put(g, ex + 2, ey + 1, "K")
        elif eyes == "wide":
            rect(g, ex, ey - 1, 2, 3, "K")
        elif eyes == "up":
            rect(g, ex, ey - 1, 2, 2, "K")
    arm(g, "L", left, dy)
    arm(g, "R", right, dy)


def arm(g, side, pose, dy=0):
    x = 5 if side == "L" else 25
    v = 5 if side == "L" else 27          # coluna do braco levantado
    if pose == "down":
        rect(g, x, 35 + dy, 4, 4, "O")
    elif pose == "up":
        rect(g, x, 35, 4, 2, "O")
        rect(g, v, 29, 2, 8, "O")
    elif pose == "mid":                    # braco para fora, levemente levantado
        rect(g, x - (1 if side == "L" else 0), 34, 5, 3, "O")
    elif pose == "in":                     # mao para cima, perto da cabeca
        rect(g, x, 35, 4, 2, "O")
        rect(g, x if side == "L" else x + 2, 31, 2, 6, "O")
    elif pose == "fwd":                    # braco esticado alto, para o centro
        rect(g, x, 34, 4, 3, "O")
        rect(g, v + (2 if side == "L" else -2), 28, 2, 7, "O")


def hat(g):
    rect(g, 12, 22, 10, 7, "K")
    rect(g, 12, 27, 10, 1, "R")
    rect(g, 10, 29, 14, 2, "K")


def rabbit(g, top, ear_tilt=0):
    """Coelho de 6 colunas (14..19), 8 linhas, com a linha 'top' no alto."""
    rect(g, 14, top, 2, 4, "W")
    rect(g, 18 + ear_tilt, top, 2, 4, "W")
    put(g, 15, top + 1, "S")
    put(g, 18 + ear_tilt, top + 1, "S")
    rect(g, 14, top + 4, 6, 4, "W")
    put(g, 15, top + 5, "K")
    put(g, 18, top + 5, "K")
    rect(g, 16, top + 6, 2, 1, "S")


def wand(g, tip_c, tip_r):
    """Varinha do cabo (27,27) ate a ponta (tip_c, tip_r)."""
    steps = max(abs(27 - tip_c), abs(27 - tip_r))
    for k in range(steps + 1):
        put(g, round(27 + (tip_c - 27) * k / steps), round(27 + (tip_r - 27) * k / steps), "K")
    put(g, tip_c, tip_r, "W")


# ---------------------------------------------------------------- animacoes
def magic():
    F = []

    def add(g, ms):
        F.append((g, ms))

    g = blank(); body(g); add(g, 500)
    g = blank(); body(g, eyes="open", right="up"); wand(g, 26, 25); add(g, 300)
    for k in range(2):                                  # sacode a varinha, o chapeu aparece numa nuvem de estrelas
        g = blank(); body(g, right="up"); wand(g, 24, 21); star(g, 17, 25, "Y", True); dot(g, 13, 21, "W"); dot(g, 21, 20, "W"); add(g, 170)
        g = blank(); body(g, right="up"); wand(g, 25, 24); star(g, 17, 25, "W", True); dot(g, 12, 25, "Y"); dot(g, 22, 22, "Y"); add(g, 170)
    g = blank(); body(g, right="up"); hat(g); wand(g, 25, 24); star(g, 11, 20, "Y"); star(g, 23, 21, "W"); add(g, 300)
    g = blank(); body(g, right="up", eyes="up"); hat(g); wand(g, 22, 25); add(g, 200)
    for k in range(2):                                   # toca no chapeu
        g = blank(); body(g, right="up", eyes="up"); hat(g); wand(g, 21, 22); star(g, 17, 20, "Y"); add(g, 180)
        g = blank(); body(g, right="up", eyes="up"); hat(g); wand(g, 22, 25); add(g, 180)
    for h in (1, 2, 3, 4, 5, 6, 8):                      # o coelho sobe do chapeu
        g = blank(); body(g, right="up", eyes="happy"); rabbit(g, 22 - h)
        hat(g); wand(g, 25, 24)
        if h >= 6:
            star(g, 11, 17, "Y"); star(g, 23, 17, "Y")
        add(g, 140 if h < 8 else 360)
    for tilt in (0, 1, 0, 1):                            # coelho mexe a orelha
        g = blank(); body(g, right="up", eyes="happy"); rabbit(g, 14, tilt); hat(g); wand(g, 25, 24); star(g, 11 + 12 * (tilt), 16, "Y"); add(g, 200)
    g = blank(); body(g, left="up", right="up", eyes="happy"); rabbit(g, 14); hat(g); star(g, 9, 24, "Y"); star(g, 25, 24, "W"); add(g, 500)
    g = blank(); body(g, dy=1, eyes="happy", left="mid", right="mid"); hat(g); add(g, 220)   # reverencia
    g = blank(); body(g, eyes="happy"); hat(g); star(g, 17, 18, "Y", True); add(g, 260)
    g = blank(); body(g, eyes="happy"); star(g, 17, 25, "W", True); dot(g, 12, 22, "Y"); dot(g, 22, 22, "Y"); add(g, 220)
    g = blank(); body(g); add(g, 500)
    return F


def juggle():
    F = []
    BALLS = ["R", "Y", "B"]
    path = [(5, 28), (7, 24), (10, 21), (13, 19), (17, 18), (21, 19), (24, 21), (27, 24), (28, 28),
            (25, 25), (22, 23), (19, 22), (15, 22), (11, 23), (8, 25)]
    n = len(path)

    def ball(g, p, ch):
        rect(g, p[0], p[1], 2, 2, ch)

    g = blank(); body(g); F.append((g, 400))
    g = blank(); body(g, left="up", right="up", eyes="up"); ball(g, path[0], "R"); ball(g, path[8], "Y"); F.append((g, 300))
    g = blank(); body(g, left="up", right="up", eyes="up"); ball(g, path[0], "R"); ball(g, path[8], "Y"); ball(g, path[4], "B"); F.append((g, 200))
    for k in range(n * 2 + 1):
        g = blank()
        eyes = "up"
        body(g, left="up", right="up", eyes=eyes)
        for i, ch in enumerate(BALLS):
            ball(g, path[(k + i * 5) % n], ch)
        F.append((g, 120))
    for k, (cs, rs) in enumerate([((0, 0), (0, 0)), ((0, 2), (0, 0)), ((0, 5), (0, 2)), ((0, 9), (0, 5))]):
        g = blank(); body(g, left="up", right="up", eyes="wide")   # as bolas caem, uma depois da outra
        spots = [(30, 44), (33, 44), (36, 44)]
        drops = [(max(0, k - 0), 0), (max(0, k - 1), 1), (max(0, k - 2), 2)]
        for t, i in drops:
            base = path[(len(F) + i * 5) % n]
            y = min(44, base[1] + t * 8) if t else base[1]
            x = base[0] + (spots[i][0] - base[0]) * min(1, t / 3.0)
            ball(g, (round(x), y), BALLS[i])
        F.append((g, 150))
    g = blank(); body(g, eyes="wide", left="mid", right="mid")
    for i, ch in enumerate(BALLS):
        rect(g, 30 + i * 3, 44, 2, 2, ch)
    F.append((g, 450))
    g = blank(); body(g, eyes="closed", left="mid", right="mid"); dot(g, 15, 28, "Y"); dot(g, 19, 28, "Y")
    for i, ch in enumerate(BALLS):
        rect(g, 30 + i * 3, 44, 2, 2, ch)
    F.append((g, 350))
    g = blank(); body(g, dy=1, eyes="happy")
    for i, ch in enumerate(BALLS):
        rect(g, 30 + i * 3, 44, 2, 2, ch)
    F.append((g, 500))
    g = blank(); body(g, eyes="happy"); F.append((g, 400))
    return F


def crystal():
    F = []

    def turban(g):
        rect(g, 10, 28, 14, 3, "P")
        rect(g, 12, 25, 10, 3, "P")
        rect(g, 10, 30, 14, 1, "p")
        rect(g, 16, 25, 2, 2, "Y")

    def ball(g, glow):
        col = "C" if glow == 0 else "W" if glow == 1 else "B"
        rect(g, 15, 21, 4, 1, col)
        rect(g, 14, 22, 6, 4, col)
        rect(g, 15, 26, 4, 1, col)
        put(g, 15, 22, "W" if glow != 1 else "C")
        rect(g, 14, 27, 6, 1, "G")

    g = blank(); body(g); F.append((g, 400))
    g = blank(); body(g); turban(g); star(g, 17, 24, "Y"); F.append((g, 250))
    g = blank(); body(g, left="in", right="in"); turban(g); ball(g, 0); star(g, 11, 22, "W"); star(g, 23, 22, "W"); F.append((g, 350))
    for k in range(3):                                    # as maos passam sobre a bola e ela brilha
        g = blank(); body(g, left="in", right="in", eyes="closed"); turban(g); ball(g, 1)
        star(g, 10, 20 + k % 2, "Y"); star(g, 24, 20 + (k + 1) % 2, "Y"); F.append((g, 200))
        g = blank(); body(g, left="in", right="in", eyes="closed"); turban(g); ball(g, 2)
        star(g, 8, 23, "W"); star(g, 26, 23, "W"); dot(g, 17, 18, "Y"); F.append((g, 200))
    g = blank(); body(g, left="in", right="in", eyes="wide"); turban(g); ball(g, 1); star(g, 17, 18, "Y", True); F.append((g, 450))
    for k in range(3):                                    # vidente: tremor
        g = blank(); body(g, eyes="wide", left="in", right="in"); turban(g); ball(g, k % 3); star(g, 9 + k, 19, "Y"); star(g, 25 - k, 19, "W"); F.append((g, 160))
    g = blank(); body(g, eyes="happy", left="up", right="up"); turban(g); ball(g, 1); star(g, 9, 23, "Y", True); star(g, 25, 23, "Y", True); F.append((g, 500))
    g = blank(); body(g, eyes="happy"); turban(g); star(g, 17, 24, "W", True); F.append((g, 300))
    g = blank(); body(g, eyes="happy"); F.append((g, 300))
    g = blank(); body(g); F.append((g, 400))
    return F


def salute():
    frames = []
    for arm_pose, eyes, duration in (
        ("down", "open", 440), ("mid", "open", 100), ("in", "happy", 650),
        ("in", "closed", 120), ("mid", "open", 100), ("down", "open", 360),
    ):
        g = blank()
        body(g, eyes=eyes, right=arm_pose)
        frames.append((g, duration))
    return frames


def rally():
    frames = []
    for lift, duration in ((0, 430), (1, 130), (3, 180), (1, 120), (0, 130), (2, 190), (0, 470)):
        g = blank()
        pose = blank()
        body(pose, eyes="happy" if lift else "open", left="up" if lift else "down",
             right="up" if lift else "down")
        for row in range(lift, NR):
            g[row - lift] = pose[row]
        frames.append((g, duration))
    return frames


def lookout():
    frames = []
    for direction, duration in ((0, 380), (-1, 420), (0, 120), (1, 420), (0, 130), (0, 430)):
        g = blank()
        body(g, eyes="closed", left="in" if direction < 0 else "down",
             right="in" if direction > 0 else "down")
        for eye_x in (11, 21):
            rect(g, eye_x, 34, 2, 1, "O")
            rect(g, eye_x + direction, 33, 2, 2, "K")
        frames.append((g, duration))
    return frames


# ---------------------------------------------------------------- escrita do SVG
def rects(g):
    runs = []
    for j, row in enumerate(g):
        i = 0
        while i < len(row):
            ch = row[i]
            if ch == ".":
                i += 1
                continue
            k = i
            while k < len(row) and row[k] == ch:
                k += 1
            runs.append([i, j, k - i, 1, ch])
            i = k
    merged = []
    for r in runs:
        for m in merged:
            if m[0] == r[0] and m[2] == r[2] and m[4] == r[4] and m[1] + m[3] == r[1]:
                m[3] += 1
                break
        else:
            merged.append(r)
    f = lambda v: ("%.2f" % v).rstrip("0").rstrip(".")
    return "".join('<rect x="%s" y="%s" width="%s" height="%s" fill="%s"/>' % (
        f(X0 + i * U), f(Y0 + j * U), f(w * U), f(h * U), FILL[ch]) for i, j, w, h, ch in merged)


def write(name, desc, frames):
    seq = []
    for g, d in frames:
        key = tuple("".join(r) for r in g)
        if seq and seq[-1][0] == key:
            seq[-1][1] += d
        else:
            seq.append([key, d])
    uniq, ids = [], []
    for key, _ in seq:
        if key not in uniq:
            uniq.append(key)
        ids.append(uniq.index(key))
    total = sum(d for _, d in seq)
    dur = total / 1000.0
    css = ['.cm-root[data-state="%s"] .cm-frame { opacity: 0; }' % name,
           '.cm-root[data-state="%s"] .cm-frame-0 { opacity: 1; }' % name]
    spans = {n: [] for n in range(len(uniq))}
    t = 0
    for (key, d), n in zip(seq, ids):
        spans[n].append((t / total * 100, (t + d) / total * 100))
        t += d
    for n in range(len(uniq)):
        steps = {}
        for a, b in spans[n]:
            steps[a] = 1
            steps.setdefault(b, 0)
        first = 1 if steps.get(0.0) == 1 else 0
        pts = ["0%% { opacity: %d; }" % first] + ["%.6f%% { opacity: %d; }" % (p, o) for p, o in sorted(steps.items()) if 0 < p < 100]
        pts.append("100%% { opacity: %d; }" % (1 if n == ids[0] else 0))
        css.append('.cm-root[data-state="%s"] .cm-frame-%d { animation: cm-%s-%d calc(%.2fs * var(--cm-tempo, 1)) steps(1, end) var(--cm-repeat, infinite) both; }' % (name, n, name, n, dur))
        css.append("@keyframes cm-%s-%d { %s }" % (name, n, " ".join(pts)))
    css.append('.cm-root[data-paused="true"] .cm-frame { animation-play-state: paused !important; }')
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-20 -40 240 220" width="240" height="220" class="cm-root" '
           'data-state="%s" role="img" aria-label="%s" shape-rendering="crispEdges"><title>%s</title><style>%s\n</style>%s</svg>\n'
           % (name, desc, desc, "\n".join(css),
              "".join('<g class="cm-frame cm-frame-%d">%s</g>' % (n, rects([list(r) for r in key])) for n, key in enumerate(uniq))))
    (ROOT / "pet-assets" / (name + ".svg")).write_text(svg, encoding="utf-8", newline="\n")
    print("%-8s %2d frames  %.1fs  %d bytes" % (name, len(uniq), dur, len(svg)))


def main():
    write("magic", "Puts on a top hat, taps it with a wand and pulls out a rabbit.", magic())
    write("juggle", "Juggles three balls and drops them with a shrug.", juggle())
    write("crystal", "Plays fortune teller with a turban and a glowing crystal ball.", crystal())
    write("helper-salute", "Raises one arm in a salute.", salute())
    write("helper-rally", "Bounces twice with both arms raised.", rally())
    write("helper-lookout", "Scans to the left and right.", lookout())


if __name__ == "__main__":
    main()
