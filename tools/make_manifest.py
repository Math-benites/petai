"""Gera o MANIFEST.sha256 (hash de cada arquivo distribuido). Rode antes de publicar uma nova versao:

    1) edite VERSION (ex.: 1.2.0)
    2) python tools/make_manifest.py
    3) git add -A && git commit && git push      -> os usuarios recebem a atualizacao automaticamente
"""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import updater  # noqa: E402

SHIP = ["claudepet.pyw", "claudebar.py", "tray.py", "updater.py", "i18n.py", "setup.pyw", "README.md", "LICENSE", "VERSION"]


def main():
    rels = list(SHIP) + sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "pet-assets").glob("*") if p.is_file())
    rels += sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "locales").glob("*.py"))  # idiomas
    rels += sorted(p.name for p in ROOT.glob("README.*.md"))  # READMEs traduzidos
    lines = []
    for rel in rels:
        updater.safe_rel(rel)  # valida extensao/caminho
        data = (ROOT / rel).read_bytes().replace(b"\r\n", b"\n")  # o git guarda LF; o zip do GitHub vem com LF
        lines.append("%s  %s" % (hashlib.sha256(data).hexdigest(), rel))
    (ROOT / updater.MANIFEST).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("%s: %d arquivos, versao %s" % (updater.MANIFEST, len(lines), (ROOT / "VERSION").read_text().strip()))


if __name__ == "__main__":
    main()
