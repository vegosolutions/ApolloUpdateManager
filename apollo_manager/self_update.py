"""Metadados e preparação de pacotes assinados do AUM."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import stat
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import release_key


def canonical_metadata(meta: dict) -> bytes:
    return json.dumps({k: meta[k] for k in ("versao", "url", "sha256")},
                      sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def public_key() -> bytes:
    return base64.b64decode(release_key.PUBLIC_KEY_B64, validate=True)


def validate_metadata(meta: dict, public: bytes) -> dict:
    if not isinstance(meta, dict) or any(not isinstance(meta.get(k), str)
                                         for k in ("versao", "url", "sha256", "assinatura")):
        raise ValueError("Metadados AUM incompletos")
    if not re.fullmatch(r"\d+(?:\.\d+)+", meta["versao"]):
        raise ValueError("Versão AUM inválida")
    try:
        url = urlparse(meta["url"])
        if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password:
            raise ValueError("URL AUM inválida")
        if not re.fullmatch(r"[0-9a-f]{64}", meta["sha256"]):
            raise ValueError("SHA-256 AUM inválido")
        signature = base64.b64decode(meta["assinatura"], validate=True)
        Ed25519PublicKey.from_public_bytes(public).verify(signature, canonical_metadata(meta))
    except (InvalidSignature, TypeError, ValueError, KeyError) as exc:
        raise ValueError("Assinatura ou metadados AUM inválidos") from exc
    return {k: meta[k] for k in ("versao", "url", "sha256", "assinatura")}


def update_cache(path: Path, meta: dict, public: bytes) -> dict:
    from .core import write_json_atomic
    valid = validate_metadata(meta, public)
    write_json_atomic(path, valid)
    return valid


def cached_metadata(path: Path, public: bytes) -> dict | None:
    from .core import read_json
    try:
        return validate_metadata(read_json(path), public)
    except (ValueError, OSError):
        return None


def is_newer(remote: str, installed: str) -> bool:
    from .core import version_key, older_than
    return bool(version_key(remote) and version_key(installed) and older_than(installed, remote))


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def extract_verified(archive: Path, stage: Path, meta: dict) -> None:
    if file_hash(archive) != meta["sha256"]:
        raise ValueError("SHA-256 do pacote AUM não confere")
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        if len(entries) > 100000 or sum(i.file_size for i in entries) > 2 * 1024**3:
            raise ValueError("Pacote AUM excede os limites")
        seen = set()
        reserved = re.compile(r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", re.I)
        for item in entries:
            name = item.filename
            parts = name.rstrip("/").split("/")
            if (not name or "\\" in name or any(not p or p in (".", "..") or
                ":" in p or p.endswith((" ", ".")) or reserved.match(p) for p in parts)
                or stat.S_ISLNK(item.external_attr >> 16)):
                raise ValueError("Caminho inválido no ZIP AUM")
            normalized = "/".join(parts).casefold()
            if normalized in seen:
                raise ValueError("Entrada duplicada no ZIP AUM")
            seen.add(normalized)
        stage.mkdir(parents=True, exist_ok=False)
        for item in entries:
            target = stage.joinpath(*PurePosixPath(item.filename).parts)
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(item) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
    manifest = json.loads((stage / "aum-release.json").read_text(encoding="utf-8"))
    if manifest.get("versao") != meta["versao"] or not (stage / "ApolloUpdateManager.exe").is_file():
        raise ValueError("Estrutura ou versão do pacote AUM inválida")


def prepare_update(session, meta: dict, work: Path, public: bytes) -> Path:
    import shutil
    valid = validate_metadata(meta, public)
    work.mkdir(parents=True, exist_ok=False)
    try:
        archive = work / "update.zip"
        with session.get(valid["url"], stream=True, timeout=(15, 90)) as response:
            response.raise_for_status()
            from .core import _url_allowed
            if not _url_allowed(response.url):
                raise ValueError("Redirecionamento AUM inválido")
            size = 0
            with archive.open("xb") as out:
                for block in response.iter_content(1024 * 1024):
                    size += len(block)
                    if size > 1024**3:
                        raise ValueError("Download AUM excede 1 GB")
                    out.write(block)
        stage = work / "stage"
        extract_verified(archive, stage, valid)
        return stage
    except Exception:
        shutil.rmtree(work, ignore_errors=True)
        raise


def launch_self_update(manager, force: bool = False) -> bool:
    """Prepara uma troca no Windows. O chamador deve encerrar após retorno True."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return False
    from . import __version__
    from .core import read_json, write_json_atomic
    public = public_key()
    if len(public) != 32:
        return False
    meta = cached_metadata(manager.data_dir / "aum_remoto_cache.json", public)
    if not meta or not is_newer(meta["versao"], __version__):
        return False
    attempt_path = manager.data_dir / "aum_tentativa.json"
    attempt = read_json(attempt_path)
    count = int(attempt.get("tentativas", 0)) if attempt.get("versao") == meta["versao"] else 0
    delay = min(21600, 300 * 2 ** min(max(0, count - 1), 7))
    if count and not force and time.time() - float(attempt.get("em", 0)) < delay:
        return False
    target = Path(sys.executable).resolve().parent
    # A troca exige permissão de escrita no diretório pai.
    try:
        with tempfile.TemporaryFile(dir=target.parent):
            pass
    except OSError:
        manager.log("AUM: atualização adiada. Execute o AUM com permissão de escrita na instalação.")
        return False
    work = manager.data_dir / "aum_updates" / uuid.uuid4().hex
    try:
        write_json_atomic(attempt_path, {"versao": meta["versao"], "tentativas": count + 1, "em": time.time()})
        stage = prepare_update(manager.session, meta, work, public)
        helper = work / "update_swap.ps1"
        shutil.copyfile(Path(__file__).with_name("update_swap.ps1"), helper)
        config = {"target": str(target), "stage": str(stage.resolve()),
                  "data": str(manager.data_dir.resolve()), "config": str(manager.config_path.resolve()),
                  "versao": meta["versao"]}
        write_json_atomic(work / "swap.json", config)
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        subprocess.Popen([str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                          "Bypass", "-File", str(helper), "-Work", str(work)],
                         cwd=str(work.resolve()),
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            manager.log("AUM: auxiliar iniciado para aplicar a atualização.")
        except OSError:
            pass
        return True
    except Exception as exc:
        shutil.rmtree(work, ignore_errors=True)
        raise RuntimeError(f"Falha na preparação do AUM ({type(exc).__name__})") from None


def confirm_start(work: Path, token: str) -> None:
    # O auxiliar usa um token aleatório para distinguir esta tentativa.
    if not re.fullmatch(r"[a-f0-9]{32}", token):
        raise ValueError("Token inválido")
    from . import __version__
    (work / ("ready-" + token)).write_text(__version__, encoding="utf-8")
