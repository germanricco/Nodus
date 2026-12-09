"""The signature of ``latest.json``: who published a release, beyond what it holds.

The manifest carries each installer's checksum, which proves a download arrived whole,
but anyone able to publish on the repository could write a manifest of their own. So
the publisher signs it on their own computer, with an Ed25519 key that never reaches
GitHub, and Nodus takes as genuine only a manifest one of ``RELEASE_KEYS`` signed.
The signature travels beside it as ``latest.json.sig``, in base64.
"""

from __future__ import annotations

import base64
import binascii

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

SIGNATURE_NAME = "latest.json.sig"
# The public halves of the keys that sign releases, in base64. More than one, so a new
# key can be trusted in a release the old one signs.
RELEASE_KEYS: tuple[str, ...] = ("1zWkthIgbwG1MqvBFKKpElRzwBqc+Ow/KZ9zS+2OTI8=",)


class SignatureError(ValueError):
    """The manifest was not signed by any trusted key: whoever published it, Nodus does
    not install from it. A ``ValueError``, as any other manifest Nodus cannot use."""


def public_key_text(key: Ed25519PrivateKey) -> str:
    """The public half of ``key``, as ``RELEASE_KEYS`` holds it."""
    raw = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return base64.b64encode(raw).decode("ascii")


def signature_of(manifest: bytes, key: Ed25519PrivateKey) -> bytes:
    """What ``latest.json.sig`` holds for ``manifest`` signed with ``key``."""
    return base64.b64encode(key.sign(manifest)) + b"\n"


def verified(manifest: bytes, signature: bytes, keys: tuple[str, ...] | None = None) -> bytes:
    """``manifest``, if one of ``keys`` (``RELEASE_KEYS`` by default) signed it as
    ``signature`` says; otherwise ``SignatureError``."""
    try:
        raw = base64.b64decode(signature.strip(), validate=True)
    except binascii.Error as error:
        raise SignatureError("the signature is not base64") from error
    for key in RELEASE_KEYS if keys is None else keys:
        public = Ed25519PublicKey.from_public_bytes(base64.b64decode(key))
        try:
            public.verify(raw, manifest)
        except InvalidSignature:
            continue
        return manifest
    raise SignatureError("no trusted key signed the manifest")
