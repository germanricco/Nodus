"""The key that signs Nodus's releases, and the signing of one (``release_signature``).

The workflow leaves each release as a draft, which no Nodus sees. Signing it here, on
the publisher's computer, uploads ``latest.json.sig`` and only then publishes it: the
key never reaches GitHub, so whoever takes over the repository cannot sign a release.

    python scripts/release_key.py nueva            (once: creates the key, prints its
                                                    public half for RELEASE_KEYS)
    python scripts/release_key.py firmar v1.12.5   (each release, after the workflow)

The key is saved encrypted with a passphrase, outside the project and outside any
synced folder. Keep a copy of it and of its passphrase apart: without them, the
installed copies of Nodus accept no other update.
"""

from __future__ import annotations

import argparse
import getpass
import json
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    BestAvailableEncryption,
    Encoding,
    PrivateFormat,
    load_pem_private_key,
)

from nodus.services.external import release_signature
from nodus.services.external.release_manifest import MANIFEST_NAME, ReleaseManifest
from nodus.services.external.release_signature import (
    SIGNATURE_NAME,
    public_key_text,
    signature_of,
    verified,
)

KEY_PATH = Path.home() / ".nodus-release" / "release_key.pem"
GitHub = Callable[[list[str]], bytes]


class SigningError(Exception):
    """Something about the release is not as expected: nothing was uploaded."""


def create_key(path: Path, passphrase: str) -> str:
    """Creates a new key at ``path``, encrypted with ``passphrase``, and returns its
    public half. Never overwrites a key: losing one leaves Nodus without updates."""
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(
        Encoding.PEM, PrivateFormat.PKCS8, BestAvailableEncryption(passphrase.encode())
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as file:
        file.write(pem)
    return public_key_text(key)


def load_key(path: Path, passphrase: str) -> Ed25519PrivateKey:
    """The key saved at ``path``; ``ValueError`` if ``passphrase`` does not open it."""
    key = load_pem_private_key(path.read_bytes(), passphrase.encode())
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError(f"{path} no es una clave Ed25519")
    return key


def run_gh(arguments: list[str]) -> bytes:
    """Runs GitHub's ``gh`` with ``arguments`` and returns what it printed."""
    return subprocess.run(["gh", *arguments], check=True, capture_output=True).stdout


def sign_release(
    tag: str,
    key: Ed25519PrivateKey,
    github: GitHub = run_gh,
    confirm: Callable[[str], bool] = lambda question: input(question).strip().lower() == "s",
) -> None:
    """Signs the draft release ``tag``, uploads its signature and, if ``confirm`` says so,
    publishes it. Stops before uploading anything if the release is already out, its
    manifest is of another version, or Nodus does not trust ``key``."""
    if public_key_text(key) not in release_signature.RELEASE_KEYS:
        raise SigningError("Nodus no confía en esta clave: falta en RELEASE_KEYS.")
    if not json.loads(github(["release", "view", tag, "--json", "isDraft"]))["isDraft"]:
        raise SigningError(f"{tag} ya está publicado: Nodus lo ve sin firma.")
    manifest = github(["release", "download", tag, "--pattern", MANIFEST_NAME, "--output", "-"])
    release = ReleaseManifest.from_json(manifest)
    if f"v{release.version}" != tag:
        raise SigningError(f"El {MANIFEST_NAME} de {tag} es de la versión {release.version}.")
    print(f"Versión {release.version}")
    for name, installer in release.installers.items():
        print(f"  {name}  {installer.size} bytes  sha256 {installer.sha256}")
    signature = signature_of(manifest, key)
    verified(manifest, signature)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / SIGNATURE_NAME
        path.write_bytes(signature)
        github(["release", "upload", tag, str(path), "--clobber"])
    print(f"{SIGNATURE_NAME} subido.")
    if confirm(f"¿Publicar {tag}? [s/N] "):
        github(["release", "edit", tag, "--draft=false"])
        print(f"{tag} publicado.")
    else:
        print(f"{tag} quedó en borrador, firmado.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--clave", type=Path, default=KEY_PATH, help="dónde está la clave")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("nueva", help="crea la clave y muestra su mitad pública")
    sign = commands.add_parser("firmar", help="firma el borrador de un release y lo publica")
    sign.add_argument("tag", help="la etiqueta del release, como v1.12.5")
    args = parser.parse_args(argv)
    try:
        if args.command == "nueva":
            passphrase = getpass.getpass("Frase de paso: ")
            if not passphrase or passphrase != getpass.getpass("Otra vez: "):
                print("error: las frases no coinciden o están vacías", file=sys.stderr)
                return 1
            public = create_key(args.clave, passphrase)
            print(f"Clave guardada en {args.clave}. Respaldala junto con su frase.")
            print(f"Clave pública, para RELEASE_KEYS:\n{public}")
        else:
            key = load_key(args.clave, getpass.getpass("Frase de paso: "))
            sign_release(args.tag, key)
    except (OSError, ValueError, SigningError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
