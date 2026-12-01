"""Atualizacao automatica do ClaudePet a partir do repositorio no GitHub. So biblioteca padrao.

Fluxo: le VERSION remoto (pequeno) -> se for maior, baixa o zip da branch -> valida (manifesto SHA-256, extensoes
permitidas, caminhos seguros, sintaxe Python) -> faz backup dos arquivos atuais -> troca os arquivos de forma
atomica -> o app reinicia. Qualquer falha em qualquer etapa deixa a instalacao como estava.

Seguranca (leia): a autenticidade vem do HTTPS do GitHub e da conta dona do repositorio. O manifesto protege contra
download corrompido/incompleto, NAO contra quem controla o repositorio. Por isso:
  * so o repositorio fixo abaixo e hosts do GitHub sao aceitos (inclusive nos redirecionamentos);
  * so extensoes de dados/codigo Python sao instaladas (.py .pyw .svg .md .txt, LICENSE e VERSION), nunca .exe/.dll/.cmd;
  * pastas com .git (copia de desenvolvimento) nunca sao atualizadas;
  * o usuario pode desligar no menu ("Atualizacoes automaticas") e reverter ("Reverter ultima atualizacao").
"""
import hashlib
import io
import json
import os
import re
import shutil
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlparse

REPO = "Math-benites/petai"
BRANCH = "main"
RAW = "https://raw.githubusercontent.com/%s/%s/" % (REPO, BRANCH)
ZIP = "https://codeload.github.com/%s/zip/refs/heads/%s" % (REPO, BRANCH)
ALLOWED_HOSTS = {"raw.githubusercontent.com", "codeload.github.com", "github.com", "api.github.com"}
MAX_ZIP = 25 * 1024 * 1024
MAX_FILE = 8 * 1024 * 1024
ALLOWED_EXT = {".py", ".pyw", ".svg", ".md", ".txt"}
ALLOWED_NAMES = {"LICENSE", "VERSION"}
MANIFEST = "MANIFEST.sha256"
BACKUP_DIR = ".backup"
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")


class UpdateError(Exception):
    pass


def parse_version(v):
    return tuple(int(x) for x in v.split("."))


def local_version(app_dir):
    try:
        v = (Path(app_dir) / "VERSION").read_text(encoding="utf-8").strip()
        return v if VERSION_RE.match(v) else "0.0.0"
    except OSError:
        return "0.0.0"


def _open(url, hosts, ua, accept=None):
    headers = {"User-Agent": ua}
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    r = urllib.request.urlopen(req, timeout=15)
    host = urlparse(r.geturl()).hostname or ""
    if hosts is not None and host not in hosts:
        r.close()
        raise UpdateError("redirecionamento para host nao permitido: %s" % host)
    return r


def _read_capped(url, cap, hosts, ua, accept=None):
    with _open(url, hosts, ua, accept) as r:
        data = r.read(cap + 1)
    if len(data) > cap:
        raise UpdateError("download maior que o limite permitido")
    return data


API = "https://api.github.com/repos/%s" % REPO


def fetch_remote_version(raw=RAW, hosts=ALLOWED_HOSTS, ua="ClaudePet"):
    """VERSION remoto. raw.githubusercontent.com fica ate 5 min em cache depois de um push; a API do GitHub responde
    na hora (60 consultas/h sem login), entao ela vem primeiro (so no repositorio oficial) e o raw e o plano B."""
    if raw == RAW:
        try:
            v = _read_capped(API + "/contents/VERSION?ref=" + BRANCH, 64, hosts, ua,
                             "application/vnd.github.raw").decode("utf-8", "replace").strip()
            if VERSION_RE.match(v):
                return v
        except (OSError, UpdateError):
            pass
    v = _read_capped(raw + "VERSION", 64, hosts, ua).decode("utf-8", "replace").strip()
    if not VERSION_RE.match(v):
        raise UpdateError("VERSION remoto invalido")
    return v


def safe_rel(path):
    """Caminho relativo seguro (sem .., sem absoluto, sem unidade) e com extensao permitida."""
    p = path.replace("\\", "/")
    if not p or p.startswith("/") or ":" in p or any(part in ("", ".", "..") for part in p.split("/")):
        raise UpdateError("caminho inseguro no manifesto: %r" % path)
    name = p.rsplit("/", 1)[-1]
    ext = os.path.splitext(name)[1].lower()
    if name not in ALLOWED_NAMES and ext not in ALLOWED_EXT:
        raise UpdateError("tipo de arquivo nao permitido: %s" % p)
    return p


def parse_manifest(text):
    out = {}
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+)$", ln)
        if not m:
            raise UpdateError("linha invalida no manifesto")
        out[safe_rel(m.group(2).strip())] = m.group(1).lower()
    if not out:
        raise UpdateError("manifesto vazio")
    return out


def stage(zip_bytes, expected_version):
    """Valida o zip e devolve {caminho: bytes}. Levanta UpdateError se algo nao bater."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as ex:
        raise UpdateError("zip invalido: %s" % ex)
    names = [i.filename for i in zf.infolist()]
    prefix = names[0].split("/")[0] + "/" if names and "/" in names[0] else ""
    for n in names:  # zip-slip
        if n.startswith("/") or ".." in n.replace("\\", "/").split("/") or ":" in n:
            raise UpdateError("entrada insegura no zip: %r" % n)
    try:
        manifest = parse_manifest(zf.read(prefix + MANIFEST).decode("utf-8"))
    except KeyError:
        raise UpdateError("manifesto ausente no pacote")
    files = {}
    for rel, digest in manifest.items():
        try:
            info = zf.getinfo(prefix + rel)
        except KeyError:
            raise UpdateError("arquivo do manifesto ausente: %s" % rel)
        if info.file_size > MAX_FILE:
            raise UpdateError("arquivo grande demais: %s" % rel)
        data = zf.read(info)
        if hashlib.sha256(data).hexdigest() != digest:
            raise UpdateError("hash nao confere: %s" % rel)
        if rel.endswith((".py", ".pyw")):
            try:
                compile(data, rel, "exec")  # so valida a sintaxe; nada e executado
            except SyntaxError as ex:
                raise UpdateError("erro de sintaxe em %s: %s" % (rel, ex))
        files[rel] = data
    if files.get("VERSION", b"").decode("utf-8", "replace").strip() != expected_version:
        raise UpdateError("VERSION do pacote difere do anunciado")
    for required in ("claudepet.pyw", "claudebar.py", "tray.py"):
        if required not in files:
            raise UpdateError("pacote incompleto: falta %s" % required)
    return files


def apply(app_dir, files):
    """Backup + troca atomica por arquivo. Em erro, restaura tudo."""
    app_dir = Path(app_dir)
    backup = app_dir / BACKUP_DIR
    shutil.rmtree(backup, ignore_errors=True)
    backup.mkdir()
    saved = []
    try:
        for rel in files:
            cur = app_dir / rel
            if cur.exists():
                dst = backup / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(cur, dst)
                saved.append(rel)
        (backup / "_files.json").write_text(json.dumps({"saved": saved, "new": [r for r in files if r not in saved]}), encoding="utf-8")
        for rel, data in files.items():
            dest = app_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".new")
            tmp.write_bytes(data)
            os.replace(tmp, dest)
    except Exception:
        _restore(app_dir, backup)
        raise


def _restore(app_dir, backup):
    app_dir = Path(app_dir)
    try:
        meta = json.loads((backup / "_files.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        meta = {"saved": [], "new": []}
    for rel in meta["saved"]:
        src = backup / rel
        if src.exists():
            (app_dir / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, app_dir / rel)
    for rel in meta["new"]:
        try:
            (app_dir / rel).unlink()
        except OSError:
            pass


def rollback(app_dir):
    """Volta a versao anterior (a copia em .backup). Devolve True se havia backup."""
    backup = Path(app_dir) / BACKUP_DIR
    if not (backup / "_files.json").exists():
        return False
    _restore(app_dir, backup)
    shutil.rmtree(backup, ignore_errors=True)
    return True


def check_and_update(app_dir, current, raw=RAW, zip_url=ZIP, hosts=ALLOWED_HOSTS, apply_update=True, ua=None):
    """Devolve (estado, versao): 'dev', 'uptodate', 'available' (so checou) ou 'updated'. Levanta UpdateError/OSError."""
    app_dir = Path(app_dir)
    dev = (app_dir / ".git").exists()
    ua = ua or "ClaudePet/%s" % current
    remote = fetch_remote_version(raw, hosts, ua)
    if parse_version(remote) <= parse_version(current):
        return "uptodate", current
    if dev:  # copia git: so informa, nunca sobrescreve
        return "dev", remote
    if not apply_update:
        return "available", remote
    if zip_url == ZIP:  # baixa o commit exato (sem cache): o zip da branch pode vir de uma copia antiga
        try:
            sha = _read_capped(API + "/commits/" + BRANCH, 64, hosts, ua, "application/vnd.github.sha").decode("ascii", "replace").strip()
            if re.match(r"^[0-9a-f]{40}$", sha):
                zip_url = "https://codeload.github.com/%s/zip/%s" % (REPO, sha)
        except (OSError, UpdateError):
            pass
    files = stage(_read_capped(zip_url, MAX_ZIP, hosts, ua), remote)
    apply(app_dir, files)
    return "updated", remote
