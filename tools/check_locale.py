"""Checks a locale against locales/en.py:  python tools/check_locale.py es [fr de ...]   (or no args = all locales)

Verifies: same keys, same %-placeholders per string, same joke structure (roles/animations), line width limits.
"""
import importlib
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
PH = re.compile(r"%\(\w+\)[sd]|%[sd]|%\.\d+f|%%")
MAXW = 44  # display columns per joke line (CJK / full-width characters count as 2)


def width(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def ph(s):
    return sorted(PH.findall(s))


def check(code):
    en = importlib.import_module("locales.en")
    lo = importlib.import_module("locales." + code)
    errs = []
    for k in en.S:
        if k not in lo.S:
            errs.append("missing key: " + k)
        elif ph(en.S[k]) != ph(lo.S[k]):
            errs.append("placeholders differ in %s: %s vs %s" % (k, ph(en.S[k]), ph(lo.S[k])))
    for k in lo.S:
        if k not in en.S:
            errs.append("extra key: " + k)
    if not lo.S.get("d.fmt", "").isascii():
        errs.append("d.fmt must be ASCII only (Windows strftime fails on other characters)")
    if len(lo.S.get("d.days", "").split(",")) != 7:
        errs.append("d.days must have 7 comma-separated items")
    for name in ("JOKES_DUO", "JOKES_SOLO", "QUIPS", "MEET_QUIPS"):
        if len(getattr(lo, name, [])) != len(getattr(en, name)):
            errs.append("%s: %d items, expected %d" % (name, len(getattr(lo, name, [])), len(getattr(en, name))))
    for i, (a, b) in enumerate(zip(en.JOKES_DUO, getattr(lo, "JOKES_DUO", []))):
        if [(r, an) for r, _, an in a] != [(r, an) for r, _, an in b]:
            errs.append("JOKES_DUO[%d]: roles/animations must match en.py" % i)
    for i, (a, b) in enumerate(zip(en.JOKES_SOLO, getattr(lo, "JOKES_SOLO", []))):
        if [an for _, an in a] != [an for _, an in b]:
            errs.append("JOKES_SOLO[%d]: animations must match en.py" % i)
    lines = [t for j in getattr(lo, "JOKES_DUO", []) for _, t, _ in j] + [t for j in getattr(lo, "JOKES_SOLO", []) for j2 in [j] for t, _ in j2]
    for t in lines:
        if width(t) > MAXW:
            errs.append("joke line too wide (%d cols > %d): %s" % (width(t), MAXW, t))
    for t in list(getattr(lo, "QUIPS", [])) + list(getattr(lo, "MEET_QUIPS", [])):
        if width(t) > MAXW:
            errs.append("quip too wide: " + t)
    return errs


if __name__ == "__main__":
    codes = sys.argv[1:] or [p.stem for p in (ROOT / "locales").glob("*.py") if p.stem not in ("__init__", "en")]
    bad = 0
    for c in codes:
        e = check(c)
        print("%s: %s" % (c, "OK" if not e else "%d problem(s)" % len(e)))
        for x in e:
            print("   -", x)
        bad += bool(e)
    sys.exit(1 if bad else 0)
