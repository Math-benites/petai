"""PETAI: ambiente do cenario (rural / cidade pequena / capital, com ou sem mar) e seus desenhos em pixel art.

Deteccao (so se o clima real estiver ligado; roda de vez em quando, nao a cada minuto):
- nominatim.openstreetmap.org (reverse, zoom 10): tipo de lugar, populacao e se e capital;
- marine-api.open-meteo.com: ha oceano em ~12 km? (nove pontos numa unica consulta).
Sai so latitude/longitude arredondadas a 0,1 grau (~11 km), a mesma precisao do clima. Nada mais."""
import json
import math
import random
import time
import urllib.request

UA = "PETAI/1.5 (desktop pet; https://github.com/Math-benites/petai)"
URBAN = ("rural", "town", "city")


def _get_json(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def classify_urban(lat, lon):
    """'rural' | 'town' | 'city' a partir do OpenStreetMap (populacao, capital, tipo do lugar)."""
    d = _get_json("https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=%s&lon=%s&zoom=10&addressdetails=1"
                  "&extratags=1&accept-language=en" % (lat, lon))
    ex = d.get("extratags") or {}
    kind = str(d.get("addresstype") or d.get("type") or "")
    try:
        pop = int(str(ex.get("population", "")).replace(",", "").replace(".", "") or 0)
    except ValueError:
        pop = 0
    cap = str(ex.get("capital", "")) in ("2", "3", "4", "yes")
    if cap or pop >= 300000 or kind == "city":
        return "city"
    if pop >= 25000 or kind in ("town", "municipality") and pop == 0:
        return "town"
    if kind in ("village", "hamlet", "isolated_dwelling", "farm", "locality", "suburb", "neighbourhood") or 0 < pop < 25000:
        return "rural"
    return "town"


def has_sea(lat, lon, km=12):
    """True se ha oceano dentro de ~km (o modelo marinho so tem dados em celulas de mar)."""
    pts = [(lat, lon)]
    for a in range(8):
        ang = a * math.pi / 4
        pts.append((lat + km / 111.0 * math.cos(ang), lon + km / (111.0 * max(0.2, math.cos(math.radians(lat)))) * math.sin(ang)))
    u = ("https://marine-api.open-meteo.com/v1/marine?latitude=%s&longitude=%s&current=wave_height"
         % (",".join("%.3f" % p[0] for p in pts), ",".join("%.3f" % p[1] for p in pts)))
    r = _get_json(u)
    r = r if isinstance(r, list) else [r]
    return any(isinstance(x.get("current", {}).get("wave_height"), (int, float)) for x in r)


def detect(lat, lon):
    lat, lon = round(float(lat), 1), round(float(lon), 1)
    return {"urban": classify_urban(lat, lon), "coast": bool(has_sea(lat, lon)), "ll": [lat, lon], "at": time.time()}


def need_detect(env, loc):
    """Redetecta se nao ha resultado, se o local mudou mais de ~30 km ou se passaram 14 dias."""
    if not env or env.get("urban") not in URBAN or not loc:
        return True
    try:
        if abs(env["ll"][0] - float(loc["lat"])) > 0.3 or abs(env["ll"][1] - float(loc["lon"])) > 0.3:
            return True
    except (KeyError, TypeError, ValueError, IndexError):
        return True
    return time.time() - env.get("at", 0) > 14 * 86400


# ---------------------------------------------------------------- desenho
def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    ra, rb = _hex(a), _hex(b)
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(x + (y - x) * t))) for x, y in zip(ra, rb))


def draw(app, R, p, tiles, LW, h, sky, kind, env, ground_y, view_bottom):
    """Substitui morros/arvores/chao do cenario padrao. R(x, y, w, h, cor) desenha um retangulo na cena."""
    urban, coast = env["urban"], bool(env["coast"])
    night = min(1.0, p["stars"] * 1.25)
    dark = 0.55 * night + (0.18 if kind in ("cloudy", "rain", "storm", "fog") else 0.0)
    snow = kind == "snow"
    GY = ground_y

    def dim(c, k=1.0):
        c = mix(c, "#0b1020", min(0.8, dark * k))
        return mix(c, "#eef3fa", 0.3) if snow else c

    lit = night > 0.35 or kind in ("storm",)
    far = mix(sky[3], p["hill"][0], 0.55)
    near = mix(p["hill"][0], "#000000", 0.18)

    def ridge(base, amp, f1, f2, ph, col):
        for x in range(0, int(LW), 6):
            hg = round((base + amp * math.sin(x / f1 + ph) + amp * 0.45 * math.sin(x / f2 + ph * 2)) / 3) * 3
            R(x, GY - hg, 6, hg + 1, col)

    # ---- fundo distante
    if urban == "city":
        ridge(40, 7, 83, 37, 1, mix(far, sky[3], 0.45))  # serra bem de longe, quase no ceu
    else:
        ridge(54, 11, 83, 37, 1, far)
        if not coast:
            ridge(30, 8, 57, 23, 4, near)

    # ---- mar no horizonte (atras de tudo que fica em pe no chao)
    if coast:
        hz = GY - 30
        sea = mix(mix("#3f8ccc", "#14284a", night), sky[3], 0.22)
        sea2 = mix(sea, "#ffffff", 0.10 if night < 0.5 else 0.04)
        foam = mix("#eaf5ff", sea, 0.45 * night)
        R(0, hz, LW, GY - hz + 1, sea)
        for i, y in enumerate(range(hz + 6, GY, 8)):
            for x in range((i * 23) % 40, int(LW), 46):
                R(x, y, 14 + (x * 3 + i) % 9, 2, sea2)
        R(0, hz, LW, 2, mix(sea, sky[3], 0.5))  # linha do horizonte
        for off in tiles:  # velinha
            sx = off + 120
            R(sx, hz - 11, 2, 12, dim("#f3efe6"))
            R(sx + 2, hz - 10, 6, 9, dim("#ffffff"))
            R(sx - 4, hz + 1, 14, 2, dim("#7a4b2c"))
        R(0, GY - 3, LW, 3, foam)  # espuma na beira

    rng = random.Random(11)

    # ---- construcoes / vegetacao
    if urban == "city":
        _skyline(R, rng, LW, GY, far, sky, dim, lit, coast)
    elif urban == "town":
        _houses(R, rng, tiles, LW, GY, dim, lit, coast, near)
    else:
        _farm(R, rng, tiles, LW, GY, dim, near, coast)
    if coast:
        for off in tiles:
            for x, s in ((18, 1.0), (214, 1.15), (404, 0.95), (560, 1.1)):
                if off + x < LW:
                    _palm(R, off + x, GY, s, dim)

    # ---- chao
    bottom = view_bottom
    if coast:  # areia
        sand = [mix("#e8d29b", "#0b1020", dark * 0.7), mix("#d6bb7f", "#0b1020", dark * 0.7), mix("#bda068", "#0b1020", dark * 0.7)]
        if snow:
            sand = [mix(c, "#eef3fa", 0.6) for c in sand]
        if urban == "city":  # calcadao
            R(0, GY, LW, 5, dim("#b9b4aa"))
            R(0, GY + 5, LW, 2, dim("#8b867c"))
            for x in range(0, int(LW), 24):
                R(x, GY + 1, 2, 4, dim("#a09b91"))
            R(0, GY + 7, LW, bottom - GY - 7, sand[1])
        else:
            R(0, GY, LW, 4, sand[0])
            R(0, GY + 4, LW, 3, sand[1])
            R(0, GY + 7, LW, bottom - GY - 7, sand[2])
        for x in range(10, int(LW), 37):
            R(x, GY + 11 + ((x * 5) % 6), 3, 2, mix(sand[2], "#ffffff", 0.35))
        for x in range(40, int(LW), 143):  # conchinhas
            R(x, GY + 2, 3, 2, mix("#f3d9d0", "#0b1020", dark * 0.6))
    elif urban == "city":  # rua
        R(0, GY, LW, 4, dim("#a3a3ab"))
        R(0, GY + 4, LW, 3, dim("#6b6b74"))
        R(0, GY + 7, LW, bottom - GY - 7, dim("#35353d"))
        for x in range(6, int(LW), 46):
            R(x, GY + 15, 18, 2, dim("#e8d36a"))
    else:
        R(0, GY, LW, 4, p["grass"][0])
        R(0, GY + 4, LW, 3, p["grass"][1])
        R(0, GY + 7, LW, bottom - GY - 7, "#3b2f28" if urban == "rural" or True else "#3b2f28")
        for x in range(14, int(LW), 47):
            R(x, GY + 12 + ((x * 7) % 5), 4, 3, "#4d3e34")
        for x in range(8, int(LW), 31):
            R(x, GY - 3, 3, 3, p["tuft"])
    if urban == "city":  # postes de luz
        for x in range(60, int(LW), 150):
            R(x, GY - 34, 2, 34, dim("#4b4b55"))
            R(x - 4, GY - 36, 10, 3, dim("#4b4b55"))
            if lit:
                R(x - 3, GY - 33, 8, 3, "#ffe28a")
                R(x - 6, GY - 30, 14, 3, mix(sky[3], "#ffe28a", 0.25))


def _skyline(R, rng, LW, GY, far, sky, dim, lit, coast):
    cols = ["#56667f", "#68788f", "#485670", "#76688a", "#5d6c86"]
    for row, (hmin, hmax, fog) in enumerate(((62, 124, 0.45), (34, 82, 0.0))):
        x = -8 + row * 17
        while x < LW:
            w = rng.choice((24, 30, 36, 42))
            if coast and rng.random() < (0.45 if row == 0 else 0.3):
                x += w + rng.choice((18, 30))  # vao: aparece o mar
                continue
            hh = rng.randrange(hmin, hmax, 6)
            base = mix(rng.choice(cols), far if row == 0 else "#000000", fog if row == 0 else 0.22)
            col = dim(base)
            R(x, GY - hh, w, hh + 1, col)
            R(x, GY - hh, w, 2, mix(col, "#ffffff", 0.12))
            if rng.random() < 0.3:  # antena / caixa d'agua
                R(x + w // 2 - 1, GY - hh - 9, 2, 9, col)
            ww, wh, gx, gy_ = 4, 5, 9, 12
            if row == 1 or hh > 90:
                for yy in range(GY - hh + 8, GY - 6, gy_):
                    for xx in range(x + 4, x + w - 5, gx):
                        if lit:
                            if rng.random() < 0.55:
                                R(xx, yy, ww, wh, "#ffd56a" if rng.random() < 0.8 else "#fff1b8")
                        elif row == 1 and rng.random() < 0.6:
                            R(xx, yy, ww, wh, mix(col, "#b9d6f0", 0.35))
            x += w + rng.choice((0, 2, 4))


def _houses(R, rng, tiles, LW, GY, dim, lit, coast, near):
    walls = ["#eadbb8", "#dba36c", "#a4c8dc", "#e3b4b4", "#cfd8a5"]
    for off in tiles:
        for k, x in enumerate((10, 128, 255, 388, 512)):
            x += off
            if x > LW:
                continue
            if k == 2 and not coast:  # igrejinha
                w, hh = 22, 30
                R(x, GY - hh, w, hh, dim("#ede6d6"))
                R(x + 8, GY - hh - 18, 6, 18, dim("#ede6d6"))
                R(x + 7, GY - hh - 22, 8, 4, dim("#a5483a"))
                R(x + 10, GY - hh - 28, 2, 6, dim("#d6c26a"))
                R(x + 8, GY - 14, 6, 14, dim("#6b4a33"))
                continue
            w, hh = rng.choice((30, 36, 42)), rng.choice((24, 30))
            wall = dim(rng.choice(walls))
            R(x, GY - hh, w, hh, wall)
            roof = dim("#a5483a")
            for i in range(0, 4):  # telhado em degraus
                R(x - 3 + i * 3, GY - hh - 4 - i * 3, w + 6 - i * 6, 4, roof)
            R(x + w // 2 - 3, GY - 14, 6, 14, dim("#6b4a33"))
            for wx in (x + 5, x + w - 11):
                R(wx, GY - hh + 7, 6, 6, "#ffd56a" if lit else dim("#9ec4e6"))
        if not coast:
            for x, s in ((60, 0.8), (210, 1.0), (330, 0.9), (470, 1.1), (578, 0.8)):
                _tree(R, off + x, GY, s, near)


def _tree(R, x, GY, s, near):
    tc = mix(near, "#000000", 0.3)
    R(x - 3, GY - 6 * s, 6, 6 * s, tc)
    R(x - 12 * s, GY - 18 * s, 24 * s, 9 * s, tc)
    R(x - 9 * s, GY - 27 * s, 18 * s, 9 * s, tc)
    R(x - 5 * s, GY - 36 * s, 10 * s, 9 * s, tc)


def _farm(R, rng, tiles, LW, GY, dim, near, coast):
    for off in tiles:
        x = off + 205  # celeiro + silo
        R(x, GY - 34, 54, 34, dim("#a8352e"))
        for i in range(0, 4):
            R(x - 4 + i * 4, GY - 38 - i * 4, 62 - i * 8, 4, dim("#6b3a2c"))
        R(x + 20, GY - 22, 14, 22, dim("#e9dcc6"))
        R(x + 20, GY - 22, 14, 2, dim("#e9dcc6"))
        R(x + 26, GY - 22, 2, 22, dim("#a8352e"))
        R(x - 16, GY - 52, 14, 52, dim("#b9bcc2"))
        R(x - 18, GY - 56, 18, 4, dim("#8c8f96"))
        wx = off + 395  # moinho de vento
        R(wx, GY - 46, 4, 46, dim("#6f6f78"))
        R(wx - 12, GY - 48, 28, 3, dim("#d9d9de"))
        R(wx + 1, GY - 60, 2, 28, dim("#d9d9de"))
        for px in range(off + 270, off + 350, 10):  # cerca
            R(px, GY - 12, 2, 12, dim("#8a6a45"))
        R(off + 270, GY - 10, 82, 2, dim("#8a6a45"))
        R(off + 270, GY - 5, 82, 2, dim("#8a6a45"))
        hx = off + 450  # fardo de feno
        R(hx, GY - 10, 20, 10, dim("#d9b455"))
        R(hx + 4, GY - 15, 12, 5, dim("#d9b455"))
        if not coast:
            for tx, s in ((34, 1.0), (96, 0.8), (160, 1.1), (520, 1.0), (572, 0.8)):
                _tree(R, off + tx, GY, s, near)


def _palm(R, x, GY, s, dim):
    trunk = dim("#7a5a3a")
    for i in range(6):  # tronco levemente curvo
        R(x + (i * i) // 5 * 1, GY - (i + 1) * 6 * s, 4, 7 * s, trunk)
    tx, ty = x + 7, GY - 38 * s
    leaf = dim("#2f8a4a")
    leaf2 = dim("#3fa65c")
    R(tx - 2, ty - 3, 6, 5, leaf2)
    for dx, dy, w in ((-18, 0, 17), (4, 0, 17), (-13, -5, 12), (3, -5, 12), (-9, 4, 9), (2, 4, 9)):
        R(tx + dx * s, ty + dy * s, w * s, 4 * s, leaf)
    R(tx, ty + 3, 4, 4, dim("#6b4a2a"))  # coco
