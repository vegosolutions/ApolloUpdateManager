from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shutil
import stat
import time
import zlib
import uuid
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Callable
from urllib.parse import urlparse

import requests

DEFAULT_URL = (
    "https://ob-wzsp05.winov.com.br/wz01-linx01/dms/DVI/Versoes/"
    "v5.19/Pacote_Evolutivo/DVI_Pacote_Evolutivo_LINXDMS_v5.19.zip"
)
Progress = Callable[[str, float | None], None]


class UpdatesPaused(RuntimeError):
    """Pausa explícita enviada pela configuração central válida."""


def windows_data_dir(programdata: Path, localappdata: Path) -> Path:
    """Preserva piloto em ProgramData; novos usuários utilizam dados individuais."""
    previous = programdata / "ApolloUpdateManager"
    if (previous / "config.json").is_file():
        return previous
    return localappdata / "ApolloUpdateManager"


def base_dir() -> Path:
    if os.name == "nt":
        programdata = Path(os.environ.get("PROGRAMDATA", str(Path.home())))
        localappdata = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / 'AppData' / 'Local')))
        return windows_data_dir(programdata, localappdata)
    return Path.home() / ".apollo-update-manager"


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{uuid.uuid4().hex}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"JSON inválido: {path}")
    return value


def _url_allowed(url: str) -> bool:
    """Aceita endereços de download HTTP ou HTTPS de qualquer domínio."""
    try:
        parsed = urlparse(url)
        return parsed.scheme in ("http", "https") and bool(parsed.hostname) and parsed.port != 0
    except (ValueError, TypeError):
        return False


@dataclass
class Settings:
    destino: str = r"C:\Apollo\Atualiza"
    url_config_remota: str = ""
    url_fallback: str = DEFAULT_URL
    intervalo_minutos: int = 60
    hosts_download_permitidos: list[str] | None = None  # Compatibilidade com configurações antigas; ignorado.
    destino_exclusivo_confirmado: bool = False
    max_extraido_gb: int = 15

    @classmethod
    def load(cls, path: Path) -> "Settings":
        if not path.exists():
            settings = cls()
            settings.save(path)
            return settings
        values = read_json(path)
        return cls(**{field: values[field] for field in cls.__dataclass_fields__ if field in values})

    def save(self, path: Path) -> None:
        self.validate()
        write_json_atomic(path, asdict(self))

    def validate(self) -> None:
        if not self.destino.strip() or len(Path(self.destino).parts) < 2:
            raise ValueError("Escolha uma pasta de destino específica, não uma raiz de disco.")
        if not 5 <= int(self.intervalo_minutos) <= 1440:
            raise ValueError("O intervalo deve ficar entre 5 e 1440 minutos.")
        if not 1 <= int(self.max_extraido_gb) <= 100:
            raise ValueError("O limite extraído deve ficar entre 1 e 100 GB.")
        if not _url_allowed(self.url_fallback):
            raise ValueError("A URL de fallback deve ser um endereço HTTP ou HTTPS válido.")
        if self.url_config_remota:
            central = self.url_config_remota
            if central.startswith("\\\\") or central.startswith("//"):
                if not central.lower().endswith(".json"):
                    raise ValueError("O compartilhamento UNC deve apontar para um JSON.")
            else:
                parsed = urlparse(central)
                if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                    raise ValueError("O JSON central deve ser HTTPS ou um caminho UNC \\\\servidor\\compartilhamento\\arquivo.json.")


@dataclass(frozen=True)
class RemoteInfo:
    versao: str
    url: str
    etag: str
    last_modified: str
    length: int
    accept_ranges: bool

    def to_dict(self) -> dict:
        return asdict(self)


def version_key(raw: str) -> tuple[int, ...] | None:
    match = re.fullmatch(r"v?(\d+(?:\.\d+)*)", str(raw).strip(), re.IGNORECASE)
    if not match:
        return None
    return tuple(int(n) for n in match.group(1).split("."))


def older_than(version: str, prior: str) -> bool:
    a, b = version_key(version), version_key(prior)
    if a is None or b is None:
        return False
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) < b + (0,) * (width - len(b))


def http_date(raw: str) -> dt.datetime | None:
    from email.utils import parsedate_to_datetime
    try:
        value = parsedate_to_datetime(raw)
        return value.astimezone(dt.timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None


def unchanged(current: RemoteInfo, last: dict) -> bool:
    if not last or current.url != last.get("url") or current.versao != last.get("versao"):
        return False
    if current.etag and last.get("etag"):
        return current.etag == last["etag"] and current.length == last.get("length")
    if current.last_modified and last.get("last_modified"):
        return (current.last_modified == last["last_modified"] and
                current.length == last.get("length"))
    # Só o tamanho do ZIP nunca é considerado prova de igualdade.
    return False


def older_package(current: RemoteInfo, previous: dict) -> bool:
    if not previous:
        return False
    if older_than(current.versao, str(previous.get("versao", ""))):
        return True
    if current.url == previous.get("url") and current.versao == previous.get("versao"):
        new_date, old_date = http_date(current.last_modified), http_date(previous.get("last_modified", ""))
        if new_date and old_date and new_date < old_date:
            return True
    return False


class ProcessLock:
    """Impede duas instâncias simultâneas de escrever no mesmo cache/destino."""
    def __init__(self, path: Path):
        self.path = path
        self.fd = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fd = self.path.open("a+b")
        self.fd.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                self.fd.seek(0)
                self.fd.write(b"0")
                self.fd.flush()
                self.fd.seek(0)
                msvcrt.locking(self.fd.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (OSError, BlockingIOError) as exc:
            self.fd.close()
            self.fd = None
            raise RuntimeError("Outra execução do Apollo Update Manager já está em andamento.") from exc
        return self

    def __exit__(self, *exc):
        if self.fd:
            if os.name == "nt":
                import msvcrt
                self.fd.seek(0)
                msvcrt.locking(self.fd.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fd.fileno(), fcntl.LOCK_UN)
            self.fd.close()


class ApolloUpdater:
    def __init__(self, config_path: Path | None = None, progress: Progress | None = None,
                 session: requests.Session | None = None):
        self.config_path = Path(config_path or base_dir() / "config.json")
        self.data_dir = self.config_path.parent
        self.state_path = self.data_dir / "estado.json"
        self.cache_dir = self.data_dir / "cache"
        self.log_path = self.data_dir / "historico.log"
        self.manifest_path = self.data_dir / "manifesto_local.json"
        self.backup_manifest_path = self.data_dir / "manifesto_backup.json"
        self.settings = Settings.load(self.config_path)
        self.session = session or requests.Session()
        self.progress = progress or (lambda _text, _ratio=None: None)
        self.session.headers.update({"User-Agent": "ApolloUpdateManager/0.2", "Accept-Encoding": "identity"})

    def log(self, message: str, ratio: float | None = None) -> None:
        self.progress(message, ratio)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        if ratio is None:  # evitar um log por bloco baixado
            # Mantém histórico limitado, preservando até três arquivos anteriores.
            if self.log_path.exists() and self.log_path.stat().st_size >= 5 * 1024 * 1024:
                for i in (3, 2, 1):
                    source = self.log_path.with_name(self.log_path.name + (f".{i-1}" if i > 1 else ""))
                    target = self.log_path.with_name(self.log_path.name + f".{i}")
                    if source.exists():
                        os.replace(source, target)
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(f"{now_iso()} | {message}\n")

    def state(self) -> dict:
        return read_json(self.state_path)

    def _cache_config(self) -> dict:
        return read_json(self.data_dir / "config_remota_cache.json")

    def _remember_dms_fallback(self, url: str) -> None:
        """Sincroniza apenas o fallback, preservando as demais configurações."""
        try:
            values = read_json(self.config_path)
            if not values or values.get("url_config_remota", "") != self.settings.url_config_remota:
                return
            if values.get("url_fallback") != url:
                values["url_fallback"] = url
                write_json_atomic(self.config_path, values)
            self.settings.url_fallback = url
        except (OSError, ValueError):
            self.log("Não foi possível sincronizar o fallback na configuração local.")

    def resolve_source(self) -> tuple[str, str, str]:
        """Devolve versão, URL e origem. Nunca faz fallback para versão antiga após cache válido."""
        s = self.settings
        if s.url_config_remota:
            try:
                if s.url_config_remota.startswith(("\\\\", "//")):
                    central_file = Path(s.url_config_remota)
                    if central_file.stat().st_size > 64_000:
                        raise ValueError("JSON central acima do tamanho esperado")
                    document = read_json(central_file)
                else:
                    response = self.session.get(s.url_config_remota, timeout=(8, 12), allow_redirects=True)
                    response.raise_for_status()
                    if urlparse(response.url).scheme != "https":
                        raise ValueError("Redirecionamento do JSON para HTTP bloqueado")
                    if len(response.content) > 64_000:
                        raise ValueError("JSON central acima do tamanho esperado")
                    document = response.json()
                if not isinstance(document, dict):
                    raise ValueError("JSON remoto inválido")
                if document.get("ativo") is False:
                    raise UpdatesPaused("Atualizações pausadas pela configuração central")
                if document.get("aum"):
                    from .self_update import public_key, update_cache
                    try:
                        update_cache(self.data_dir / "aum_remoto_cache.json", document["aum"], public_key())
                    except (ValueError, OSError):
                        self.log("Metadados AUM ausentes ou inválidos; cache anterior preservado.")
                version, url = str(document["versao"]), str(document["url"])
                if not _url_allowed(url):
                    raise ValueError("URL de download inválida")
                if not version_key(version):
                    raise ValueError("Versão do JSON remoto inválida")
                old = self._cache_config()
                if old and older_than(version, str(old.get("versao", ""))):
                    raise ValueError("JSON central aponta para uma versão anterior à do cache")
                write_json_atomic(self.data_dir / "config_remota_cache.json", {"versao": version, "url": url})
                self._remember_dms_fallback(url)
                return version, url, "servidor"
            except (requests.RequestException, ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
                self.log(f"Configuração central indisponível/inválida: {exc}; consultando cache local.")
        cached = self._cache_config()
        if cached and _url_allowed(str(cached.get("url", ""))) and version_key(str(cached.get("versao", ""))):
            self._remember_dms_fallback(str(cached["url"]))
            return str(cached["versao"]), str(cached["url"]), "cache local"
        match = re.search(r"/v(\d+(?:\.\d+)+)/", s.url_fallback, flags=re.IGNORECASE)
        version = match.group(1) if match else "desconhecida"
        return version, s.url_fallback, "fallback da instalação"

    def head(self, version: str, url: str) -> RemoteInfo:
        if not _url_allowed(url):
            raise ValueError("URL de download inválida")
        response = self.session.head(url, allow_redirects=True, timeout=(10, 30))
        try:
            if response.status_code in (403, 405, 501):
                # Alguns servidores proíbem HEAD. Pede somente 1 byte e fecha imediatamente.
                response.close()
                response = self.session.get(url, headers={"Range": "bytes=0-0"},
                                            stream=True, allow_redirects=True, timeout=(10, 30))
            response.raise_for_status()
            if not _url_allowed(response.url):
                raise ValueError("URL de redirecionamento inválida")
            if response.status_code == 206:
                content_range = response.headers.get("Content-Range", "")
                match = re.fullmatch(r"bytes 0-0/(\d+)", content_range)
                if not match:
                    raise ValueError("Content-Range inválido na consulta HTTP")
                length = int(match.group(1))
            else:
                length = int(response.headers.get("Content-Length", "0"))
            if length <= 0:
                raise ValueError("O servidor não informou um tamanho de pacote válido")
            return RemoteInfo(
                versao=version, url=url,
                etag=response.headers.get("ETag", ""),
                last_modified=response.headers.get("Last-Modified", ""),
                length=length,
                accept_ranges=response.headers.get("Accept-Ranges", "").lower() == "bytes"
                or response.status_code == 206
            )
        finally:
            response.close()

    def _manifest_from_zip(self, archive_path: Path, remote: dict) -> dict:
        """Gera lista confiável a partir do diretório do ZIP, sem extrair novamente."""
        files: dict[str, dict] = {}
        seen: set[str] = set()
        with zipfile.ZipFile(archive_path) as archive:
            info_list = archive.infolist()
            if len(info_list) > 150_000:
                raise ValueError("Quantidade de entradas ZIP excede limite")
            for item in info_list:
                rel = self._safe_zip_name(item.filename)
                normalized = rel.as_posix()
                folded = normalized.casefold()
                if folded in seen:
                    raise ValueError(f"Entrada repetida no ZIP: {normalized}")
                seen.add(folded)
                if item.is_dir():
                    continue
                unix_mode = (item.external_attr >> 16) & 0xFFFF
                if item.create_system == 3 and stat.S_IFMT(unix_mode) not in (0, stat.S_IFREG):
                    raise ValueError(f"Tipo de arquivo proibido no ZIP: {normalized}")
                files[normalized] = {"tamanho": item.file_size, "crc32": f"{item.CRC:08x}"}
        if not files:
            raise ValueError("ZIP sem arquivos para auditar")
        return {"remoto": remote, "arquivos": files, "criado_em": now_iso()}

    @staticmethod
    def _validate_manifest(destination: Path, manifest: dict, deep: bool = False) -> tuple[int, list[str]]:
        files = manifest.get("arquivos", {})
        if not isinstance(files, dict) or not files:
            return 0, ["Manifesto de arquivos ausente ou inválido"]
        errors: list[str] = []
        checked = 0
        if not destination.is_dir() or destination.is_symlink():
            return 0, ["Pasta de destino ausente ou inválida"]
        for name, data in files.items():
            checked += 1
            try:
                rel = ApolloUpdater._safe_zip_name(name)
                target = destination.joinpath(*rel.parts)
                probe = target
                while probe != destination:
                    if probe.is_symlink():
                        raise ValueError("Caminho contém link simbólico")
                    probe = probe.parent
                if not target.is_file():
                    raise ValueError("Arquivo ausente")
                if target.stat().st_size != data["tamanho"]:
                    raise ValueError("Tamanho diferente")
                if deep:
                    value = 0
                    with target.open("rb") as stream:
                        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                            value = zlib.crc32(chunk, value)
                    if f"{value:08x}" != data["crc32"]:
                        raise ValueError("CRC32 diferente")
            except (OSError, KeyError, TypeError, ValueError) as exc:
                # Acumula somente dez exemplos para logs e interface não crescerem demais.
                if len(errors) < 10:
                    errors.append(f"{name}: {exc}")
        return checked, errors

    def _ensure_manifest(self, success: dict) -> dict:
        """Migra instalação 0.1 usando ZIP local, sem 1 GB de download novo."""
        remote = success.get("remoto", {})
        manifest = read_json(self.manifest_path)
        if manifest.get("remoto") == remote and manifest.get("arquivos"):
            return manifest
        archive = self.cache_dir / "pacote.zip"
        meta = read_json(self.cache_dir / "pacote.zip.json")
        if (remote and archive.is_file() and meta.get("remoto") == remote and
                meta.get("sha256_local") and meta.get("sha256_local") == success.get("sha256_local")):
            # Validação completa do ZIP cacheado só uma vez, no upgrade de 0.1 para 0.2.
            hashed = hashlib.sha256()
            with archive.open("rb") as stream:
                for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                    hashed.update(chunk)
            if hashed.hexdigest() == meta["sha256_local"]:
                manifest = self._manifest_from_zip(archive, remote)
                write_json_atomic(self.manifest_path, manifest)
                self.log("Manifesto da instalação anterior criado a partir do ZIP local")
                return manifest
        return {}

    def audit(self, deep: bool = True) -> str:
        """Confere arquivos locais sem acessar a internet; valida CRC32 no modo completo."""
        with ProcessLock(self.data_dir / "execucao.lock"):
            self.settings = Settings.load(self.config_path)
            success = self.state().get("ultimo_sucesso", {})
            if not success:
                return "SEM_INSTALACAO: ainda não há atualização registrada"
            manifest = self._ensure_manifest(success)
            if not manifest:
                return "SEM_MANIFESTO: o ZIP local não está disponível para reconstruir a referência"
            checked, errors = self._validate_manifest(Path(success["destino"]), manifest, deep=deep)
            result = (f"INTEGRIDADE_OK: {checked} arquivos verificados" if not errors else
                      f"INTEGRIDADE_FALHOU: {len(errors)} problemas (amostra): " + "; ".join(errors))
            state = self.state()
            state["ultima_auditoria"] = {"em": now_iso(), "profunda": deep, "resultado": result,
                                          "remoto": success.get("remoto"), "destino": success.get("destino")}
            write_json_atomic(self.state_path, state)
            self.log(result)
            return result

    def _download_with_retries(self, info: RemoteInfo) -> tuple[Path, str]:
        for attempt in range(3):
            try:
                return self._download(info)
            except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as exc:
                if attempt == 2:
                    raise
                self.log(f"Conexão interrompida: {exc}; tentativa {attempt + 2}/3")
                time.sleep((2, 5)[attempt])
                fresh = self.head(info.versao, info.url)
                if fresh != info:
                    self._reset_partial()
                    raise RuntimeError("Pacote remoto mudou durante a transferência. Inicie nova verificação")
        raise RuntimeError("Falha inesperada no mecanismo de download")

    def _cleanup_stale_stages(self, destination: Path) -> None:
        """Remove somente stages próprios abandonados há mais de dois dias."""
        if not destination.parent.is_dir():
            return
        prefix = f".{destination.name}.apollo-stage-"
        threshold = time.time() - 48 * 3600
        for path in destination.parent.iterdir():
            if (path.name.startswith(prefix) and
                re.fullmatch(re.escape(prefix) + r"[0-9a-f]{8}", path.name) and
                path.is_dir() and not path.is_symlink() and path.stat().st_mtime < threshold):
                shutil.rmtree(path)
                self.log(f"Diretório temporário antigo removido: {path.name}")

    def rollback(self) -> str:
        """Restaura a última pasta anterior, mantendo a versão trocada em backup."""
        with ProcessLock(self.data_dir / "execucao.lock"):
            self.settings = Settings.load(self.config_path)
            if not self.settings.destino_exclusivo_confirmado:
                raise PermissionError("Confirme a exclusividade da pasta antes de restaurar")
            destination = Path(self.settings.destino).expanduser()
            backup = destination.parent / f".{destination.name}.apollo-backup"
            state = self.state()
            previous = state.get("backup_info", {})
            current = state.get("ultimo_sucesso", {})
            manifest_old = read_json(self.backup_manifest_path)
            manifest_current = read_json(self.manifest_path)
            if not previous or not manifest_old or manifest_old.get("remoto") != previous.get("remoto"):
                raise RuntimeError("Não há backup anterior validado para restauração")
            if not (destination.is_dir() and backup.is_dir()) or destination.is_symlink() or backup.is_symlink():
                raise RuntimeError("Pasta atual ou backup ausente/inválido; não foi feita nenhuma alteração")
            checked, errors = self._validate_manifest(backup, manifest_old, deep=True)
            if errors:
                raise RuntimeError(f"Backup inválido; restauração bloqueada: {'; '.join(errors)}")
            tmp = destination.parent / f".{destination.name}.apollo-troca-{uuid.uuid4().hex[:8]}"
            destination.rename(tmp)
            try:
                backup.rename(destination)
                tmp.rename(backup)
            except Exception:
                # Reverte a troca se não foi concluída.
                if destination.exists() and not backup.exists():
                    destination.rename(backup)
                if tmp.exists() and not destination.exists():
                    tmp.rename(destination)
                raise
            write_json_atomic(self.manifest_path, manifest_old)
            if manifest_current:
                write_json_atomic(self.backup_manifest_path, manifest_current)
            else:
                self.backup_manifest_path.unlink(missing_ok=True)
            state["ultimo_sucesso"], state["backup_info"] = previous, current
            state.pop("ultima_auditoria", None)
            # Não reinstala automaticamente o pacote que acabou de ser revertido.
            state["rollback_bloqueio"] = current.get("remoto", {})
            state["ultimo_rollback"] = now_iso()
            write_json_atomic(self.state_path, state)
            self.log(f"Rollback concluído: versão restaurada {previous.get('remoto', {}).get('versao')}; "
                     "o pacote revertido fica bloqueado até que a Linx publique outro")
            return f"RESTAURADO: versão {previous.get('remoto', {}).get('versao', 'desconhecida')}"

    def check(self) -> tuple[str, RemoteInfo, str]:
        version, url, origin = self.resolve_source()
        info = self.head(version, url)
        success = self.state().get("ultimo_sucesso", {})
        last = success.get("remoto", {})
        destination = Path(self.settings.destino).expanduser()
        if older_package(info, last):
            status = "PACOTE_ANTIGO_BLOQUEADO"
        elif self.state().get("rollback_bloqueio") == info.to_dict():
            status = "ROLLBACK_BLOQUEADO"
        elif (unchanged(info, last) and destination.is_dir() and
              success.get("destino") == str(destination)):
            manifest = self._ensure_manifest(success)
            if not manifest:
                status = "VALIDACAO_LOCAL_PENDENTE"
            else:
                _, issues = self._validate_manifest(destination, manifest)
                audit = self.state().get("ultima_auditoria", {})
                if (not issues and audit.get("resultado", "").startswith("INTEGRIDADE_FALHOU") and
                        audit.get("remoto") == last and audit.get("destino") == str(destination)):
                    # Uma auditoria profunda anterior identificou arquivo de mesmo tamanho
                    # com conteúdo diferente: não aceitar a verificação rápida como OK.
                    _, issues = self._validate_manifest(destination, manifest, deep=True)
                status = "ARQUIVOS_LOCAIS_INVALIDOS" if issues else "SEM_ALTERACAO"
                if issues:
                    self.log("Verificação de arquivos locais: " + "; ".join(issues))
        else:
            status = "ATUALIZACAO_DISPONIVEL"
        updated_state = self.state()
        updated_state["ultima_verificacao"] = {
            "em": now_iso(), "situacao": status, "versao_remota": version,
            "origem_config": origin, "etag": info.etag,
            "ultima_modificacao_http": info.last_modified
        }
        write_json_atomic(self.state_path, updated_state)
        self.log(f"Consulta {status} | origem={origin} | versão={version} | tamanho={info.length} | etag={info.etag}")
        return status, info, origin

    def _reset_partial(self) -> None:
        (self.cache_dir / "pacote.zip.part").unlink(missing_ok=True)
        (self.cache_dir / "pacote.part.json").unlink(missing_ok=True)

    def _space(self, path: Path, needed: int) -> None:
        path.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(path).free
        reserve = 100 * 1024 * 1024
        if free < needed + reserve:
            raise OSError(f"Espaço insuficiente em {path}: requer {needed + reserve:,} bytes livres")

    def _download(self, info: RemoteInfo) -> tuple[Path, str]:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        part = self.cache_dir / "pacote.zip.part"
        meta_path = self.cache_dir / "pacote.part.json"
        complete = self.cache_dir / "pacote.zip"
        complete_meta = self.cache_dir / "pacote.zip.json"
        current = info.to_dict()
        saved_complete = read_json(complete_meta)
        if (complete.is_file() and complete.stat().st_size == info.length and
            saved_complete.get("remoto") == current and saved_complete.get("sha256_local")):
            # Confere o arquivo local antes de reutilizá-lo. Evita baixar 1GB
            # novamente após uma falha de extração/publicação.
            h = hashlib.sha256()
            with complete.open("rb") as cached_stream:
                for block in iter(lambda: cached_stream.read(4 * 1024 * 1024), b""):
                    h.update(block)
            if h.hexdigest() == saved_complete["sha256_local"]:
                self.log("ZIP completo preservado e reutilizado do cache local")
                return complete, h.hexdigest()
        meta = read_json(meta_path)
        current = info.to_dict()
        if meta != current:
            self._reset_partial()
        offset = part.stat().st_size if part.exists() else 0
        if offset > info.length:
            self._reset_partial()
            offset = 0
        if offset and not info.accept_ranges:
            self._reset_partial()
            offset = 0
        # Para retomada condicional exigimos ETag forte (ideal) ou Last-Modified.
        validator = info.etag if info.etag and not info.etag.startswith("W/") else info.last_modified
        if offset and not validator:
            self._reset_partial()
            offset = 0
        self._space(self.cache_dir, max(0, info.length - offset))
        write_json_atomic(meta_path, current)
        if offset == info.length:
            self.log("Transferência já completa; validando arquivo parcial")
        else:
            headers = {}
            if offset:
                headers["Range"] = f"bytes={offset}-"
                headers["If-Range"] = validator
            response = self.session.get(info.url, headers=headers, stream=True,
                                        allow_redirects=True, timeout=(15, 90))
            try:
                if not _url_allowed(response.url):
                    raise ValueError("URL de redirecionamento inválida")
                if response.status_code == 412:
                    raise RuntimeError("Pacote mudou durante o download; execute uma nova verificação")
                if response.status_code == 416:
                    raise RuntimeError("Intervalo inválido no servidor; execute uma nova verificação")
                response.raise_for_status()
                response_etag = response.headers.get("ETag", "")
                if info.etag and response_etag and info.etag != response_etag:
                    self._reset_partial()
                    raise RuntimeError("ETag mudou após a consulta; pacote parcial descartado")
                response_modified = response.headers.get("Last-Modified", "")
                if info.last_modified and response_modified and info.last_modified != response_modified:
                    self._reset_partial()
                    raise RuntimeError("Last-Modified mudou; pacote parcial descartado")
                if offset and response.status_code == 206:
                    m = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
                    if not m or int(m.group(1)) != offset or int(m.group(3)) != info.length or int(m.group(2)) < offset:
                        self._reset_partial()
                        raise RuntimeError("O servidor retornou um intervalo inconsistente")
                    mode = "ab"
                elif response.status_code == 200:
                    # Quando o servidor ignora Range, reinicia do byte zero.
                    offset = 0
                    mode = "wb"
                    response_len = int(response.headers.get("Content-Length", "0"))
                    if response_len and response_len != info.length:
                        self._reset_partial()
                        raise RuntimeError("Tamanho do recurso mudou após a verificação")
                else:
                    raise RuntimeError(f"Resposta inesperada ao baixar: HTTP {response.status_code}")
                self.log(f"Baixando pacote ({'retomada' if mode == 'ab' else 'do início'})")
                bytes_written = offset
                with part.open(mode) as out:
                    for block in response.iter_content(chunk_size=1024 * 1024):
                        if not block:
                            continue
                        out.write(block)
                        bytes_written += len(block)
                        self.progress("Baixando", min(1.0, bytes_written / info.length))
            finally:
                response.close()
        if not part.is_file() or part.stat().st_size != info.length:
            raise RuntimeError("Download incompleto; bytes parciais preservados para próxima tentativa")
        self.log("Download completo; calculando SHA-256 local e conferindo ZIP")
        hasher = hashlib.sha256()
        with part.open("rb") as stream:
            for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                hasher.update(block)
        digest = hasher.hexdigest()
        # Arquivo completo separado do .part, sem necessidade de download duplicado.
        os.replace(part, complete)
        write_json_atomic(complete_meta, {"remoto": current, "sha256_local": digest})
        meta_path.unlink(missing_ok=True)
        return complete, digest

    @staticmethod
    def _safe_zip_name(name: str) -> PurePosixPath:
        if not name or name.startswith(("/", "\\")) or "\\" in name or "\x00" in name:
            raise ValueError(f"Caminho perigoso no ZIP: {name!r}")
        pure = PurePosixPath(name.rstrip("/"))
        if not pure.parts or any(p in (".", "..") for p in name.rstrip("/").split("/")):
            raise ValueError(f"Navegação insegura no ZIP: {name!r}")
        for component in pure.parts:
            if (re.search(r'[<>:"|?*\x00-\x1f]', component) or
                component.rstrip(" .") != component or
                component.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *{f"COM{i}" for i in range(1, 10)}, *{f"LPT{i}" for i in range(1, 10)}}):
                raise ValueError(f"Nome incompatível com Windows no ZIP: {name!r}")
        return pure

    def _extract(self, zip_path: Path, destination: Path) -> tuple[int, int]:
        max_bytes = self.settings.max_extraido_gb * 1000 ** 3
        total = 0
        members = []
        seen: set[str] = set()
        with zipfile.ZipFile(zip_path) as archive:
            infos = archive.infolist()
            if len(infos) > 150_000:
                raise ValueError("Quantidade de entradas ZIP excede limite")
            for item in infos:
                path = self._safe_zip_name(item.filename)
                key = str(path).casefold()
                if key in seen:
                    raise ValueError(f"Entradas repetidas no ZIP: {item.filename}")
                seen.add(key)
                unix_mode = (item.external_attr >> 16) & 0xFFFF
                if item.create_system == 3 and stat.S_IFMT(unix_mode) not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise ValueError(f"Link ou tipo de arquivo proibido no ZIP: {item.filename}")
                total += item.file_size
                if total > max_bytes:
                    raise ValueError(f"Conteúdo ZIP acima do limite de {self.settings.max_extraido_gb} GB")
                members.append((item, path))
            if not any(not it.is_dir() for it, _ in members):
                raise ValueError("ZIP não contém arquivos")
            self._space(destination.parent, total)
            self.log(f"Extraindo {len(members)} entradas ({total:,} bytes estimados)")
            for i, (item, rel) in enumerate(members, start=1):
                target = destination.joinpath(*rel.parts)
                if item.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(item, "r") as src, target.open("wb") as dst:
                        shutil.copyfileobj(src, dst, length=1024 * 1024)
                if i % 30 == 0 or i == len(members):
                    self.progress("Extraindo e verificando CRC", i / len(members))
        return len(members), total

    def _deploy(self, stage: Path, destination: Path) -> None:
        """Troca pastas no mesmo volume e restaura a anterior se a publicação falhar."""
        backup = destination.parent / f".{destination.name}.apollo-backup"
        if not self.settings.destino_exclusivo_confirmado:
            raise PermissionError("Publicação bloqueada: confirme que a pasta de destino é exclusiva para atualizações")
        if destination.is_symlink() or backup.is_symlink():
            raise ValueError("Não é permitido utilizar atalhos simbólicos no destino/backup")
        if not destination.exists() and backup.exists():
            backup.rename(destination)  # recupera possível publicação interrompida
            self.log("Pasta anterior recuperada de uma implantação interrompida")
        if backup.exists():
            if not destination.exists():
                raise RuntimeError("Backup existente e destino ausente; publicação interrompida")
            shutil.rmtree(backup)
        had_previous = destination.exists()
        if had_previous:
            destination.rename(backup)
        try:
            stage.rename(destination)
        except Exception:
            if had_previous and backup.exists() and not destination.exists():
                backup.rename(destination)
            raise
        self.log(f"Publicação concluída em {destination}; cópia anterior: {backup if had_previous else 'não havia'}")

    def run(self, check_only: bool = False, force: bool = False) -> str:
        with ProcessLock(self.data_dir / "execucao.lock"):
            self.settings = Settings.load(self.config_path)
            self.settings.validate()
            destination = Path(self.settings.destino).expanduser()
            if destination == destination.parent:
                raise ValueError("Não é permitido publicar na raiz de um volume")
            if not check_only and not self.settings.destino_exclusivo_confirmado:
                raise PermissionError("Confirme a pasta exclusiva de atualizações nas configurações antes de atualizar")
            # Restaura primeiro um backup órfão de uma publicação interrompida.
            backup = destination.parent / f".{destination.name}.apollo-backup"
            if not check_only and not destination.exists() and backup.exists():
                backup.rename(destination)
            if not check_only:
                self._cleanup_stale_stages(destination)
            status, info, origin = self.check()
            if check_only:
                return f"{status} | {info.versao} | {origin} | {info.length:,} bytes"
            if status == "PACOTE_ANTIGO_BLOQUEADO" and not force:
                return "PACOTE_ANTIGO_BLOQUEADO: versão anterior não será instalada sem --forcar"
            if status == "ROLLBACK_BLOQUEADO" and not force:
                return "ROLLBACK_BLOQUEADO: pacote revertido; aguardando nova atualização do fornecedor"
            if status == "SEM_ALTERACAO" and not force:
                return "SEM_ALTERACAO: pacote já preparado e publicado"
            # Guarda a referência do pacote anterior ANTES de sobrescrever o ZIP
            # cacheado: essencial para instalações ainda provenientes da v0.1.
            previous_state = self.state().get("ultimo_sucesso", {})
            previous_manifest = self._ensure_manifest(previous_state) if previous_state else {}
            downloaded, digest = self._download_with_retries(info)
            destination.parent.mkdir(parents=True, exist_ok=True)
            stage = destination.parent / f".{destination.name}.apollo-stage-{uuid.uuid4().hex[:8]}"
            try:
                stage.mkdir()
                files, extracted = self._extract(downloaded, stage)
                new_manifest = self._manifest_from_zip(downloaded, info.to_dict())
                had_previous = destination.is_dir()
                self._deploy(stage, destination)
            except Exception:
                shutil.rmtree(stage, ignore_errors=True)
                raise
            previous = self.state()
            if had_previous and previous_state and previous_manifest:
                write_json_atomic(self.backup_manifest_path, previous_manifest)
                previous["backup_info"] = previous_state
            else:
                self.backup_manifest_path.unlink(missing_ok=True)
                previous.pop("backup_info", None)
            write_json_atomic(self.manifest_path, new_manifest)
            previous.pop("rollback_bloqueio", None)
            previous.pop("ultima_auditoria", None)
            previous["ultimo_sucesso"] = {
                "remoto": info.to_dict(), "origem_config": origin,
                "sha256_local": digest, "arquivos_zip": files,
                "tamanho_extraido": extracted, "concluido_em": now_iso(),
                "destino": str(destination)
            }
            write_json_atomic(self.state_path, previous)
            self.log(f"Atualização instalada: v{info.versao} / SHA-256 {digest}")
            return f"ATUALIZADO: versão {info.versao}, {files} entradas extraídas"
