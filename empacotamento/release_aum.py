"""Ferramenta local de release. Execute com python -m empacotamento.release_aum."""
import argparse
import base64
import getpass
import json
import os
import re
import zipfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from apollo_manager import __version__
from apollo_manager.self_update import canonical_metadata, file_hash, validate_metadata, public_key

ROOT = Path(__file__).resolve().parent.parent


def password():
    return (os.environ.get("AUM_KEY_PASSWORD") or getpass.getpass("Senha da chave privada: ")).encode()


def init_key(path):
    if public_key():
        raise ValueError("A chave pública já está configurada. Faça a rotação de forma controlada.")
    path = path.resolve()
    if path.is_relative_to(ROOT) or path.exists():
        raise ValueError("Use um arquivo novo fora do projeto para a chave privada")
    secret = password()
    if not secret:
        raise ValueError("A senha da chave é obrigatória")
    key = Ed25519PrivateKey.generate()
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.BestAvailableEncryption(secret))
    with path.open("xb") as stream:
        stream.write(private)
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    source = ROOT / "apollo_manager" / "release_key.py"
    source.write_text('"""Chave pública Ed25519 em Base64."""\n\nPUBLIC_KEY_B64 = "' +
                      base64.b64encode(public).decode() + '"\n', encoding="utf-8")
    print("Chave privada criada em", path)
    print("Chave pública gravada em", source)


def make_zip(dist, output, version):
    if version != __version__ or not re.fullmatch(r"\d+(?:\.\d+)+", version):
        raise ValueError("A versão deve corresponder à versão do código")
    if not (dist / "ApolloUpdateManager.exe").is_file():
        raise ValueError("Executável ausente na distribuição")
    if output.resolve().is_relative_to(dist.resolve()):
        raise ValueError("O ZIP deve ficar fora da distribuição")
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in sorted(dist.rglob("*")):
            if path.is_symlink():
                raise ValueError("Links não são permitidos na distribuição")
            if path.is_file() and path.relative_to(dist).as_posix() != "aum-release.json":
                z.write(path, path.relative_to(dist).as_posix())
        z.writestr("aum-release.json", json.dumps({"versao": version}))
    print("ZIP:", output, "\nSHA-256:", file_hash(output))


def make_metadata(archive, version, url, key_path, output):
    key = serialization.load_pem_private_key(key_path.read_bytes(), password=password())
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("A chave deve ser Ed25519")
    with zipfile.ZipFile(archive) as z:
        if json.loads(z.read("aum-release.json"))["versao"] != version:
            raise ValueError("Versão do ZIP diverge da versão informada")
    meta = {"versao": version, "url": url, "sha256": file_hash(archive)}
    meta["assinatura"] = base64.b64encode(key.sign(canonical_metadata(meta))).decode()
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if public != public_key():
        raise ValueError("A chave privada não corresponde à chave pública do AUM")
    validate_metadata(meta, public)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"aum": meta}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output.read_text(encoding="utf-8"))
    print("Arquivo:", output)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    key = sub.add_parser("init-key")
    key.add_argument("--private", type=Path, required=True)
    z = sub.add_parser("zip")
    z.add_argument("--dist", type=Path, required=True)
    z.add_argument("--output", type=Path, required=True)
    z.add_argument("--version", required=True)
    m = sub.add_parser("metadata")
    m.add_argument("--zip", type=Path, required=True)
    m.add_argument("--version", required=True)
    m.add_argument("--url", required=True)
    m.add_argument("--private", type=Path, required=True)
    m.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "init-key":
        init_key(args.private)
    elif args.command == "zip":
        make_zip(args.dist, args.output, args.version)
    else:
        make_metadata(args.zip, args.version, args.url, args.private, args.output)


if __name__ == "__main__":
    main()
