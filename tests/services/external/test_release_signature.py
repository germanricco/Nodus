"""``latest.json`` is signed on its publisher's computer, with a key that never reaches
GitHub, and Nodus takes as genuine only what that key signed: whoever takes over the
repository or its workflow can publish files, but not sign them."""

import base64
import json

import pytest
import release_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from factories import RELEASE_TEST_KEY, manifest_answer, release_site

from nodus.services.external.release_manifest import InstallerFile
from nodus.services.external.release_signature import (
    RELEASE_KEYS as SHIPPED_KEYS,  # as written in the code, before the tests' key
)
from nodus.services.external.release_signature import (
    SignatureError,
    public_key_text,
    signature_of,
    verified,
)
from nodus.services.external.update_service import (
    RETRY_AFTER_FAILURE,
    UpdateCheck,
    UpdateService,
)

MANIFEST = manifest_answer("0.3.0", installers={"Nodus-Setup-0.3.0.exe": InstallerFile(3, "ab")})
OTHER_KEY = Ed25519PrivateKey.from_private_bytes(bytes(32))


class TestVerified:
    def test_a_manifest_signed_with_the_trusted_key_is_genuine(self):
        assert verified(MANIFEST, signature_of(MANIFEST, RELEASE_TEST_KEY)) == MANIFEST

    @pytest.mark.parametrize(
        "signature",
        [
            b"",
            b"<html>Not Found</html>",
            signature_of(MANIFEST, OTHER_KEY),
            base64.b64encode(bytes(64)),
        ],
        ids=["empty", "not-a-signature", "another-key", "zeros"],
    )
    def test_anything_else_is_refused(self, signature):
        with pytest.raises(SignatureError):
            verified(MANIFEST, signature)

    def test_a_manifest_changed_after_signing_is_refused(self):
        signature = signature_of(MANIFEST, RELEASE_TEST_KEY)
        changed = MANIFEST.replace(b'"ab"', b'"cd"')  # another installer's checksum

        with pytest.raises(SignatureError):
            verified(changed, signature)

    def test_any_of_several_trusted_keys_will_do(self):
        """So a new key can be trusted in a release the old one signs."""
        keys = (public_key_text(OTHER_KEY), public_key_text(RELEASE_TEST_KEY))

        assert verified(MANIFEST, signature_of(MANIFEST, RELEASE_TEST_KEY), keys) == MANIFEST

    def test_a_signature_error_is_a_value_error(self):
        """The update check already treats a ``ValueError`` as a failed check."""
        assert issubclass(SignatureError, ValueError)


def test_nodus_ships_with_the_publishers_key():
    """Without it, every Nodus would refuse every release from then on."""
    assert SHIPPED_KEYS
    for key in SHIPPED_KEYS:
        assert len(base64.b64decode(key, validate=True)) == 32


class TestUpdateCheck:
    def test_a_signed_release_is_offered(self):
        check = UpdateService("0.2.0", release_site(MANIFEST)).check()

        assert check.release is not None and check.release.version == "0.3.0"

    def test_it_downloads_the_signature_beside_the_manifest(self):
        requested = []
        site = release_site(MANIFEST)

        def fetch(url):
            requested.append(url)
            return site(url)

        UpdateService("0.2.0", fetch).check()

        latest = "https://github.com/germanricco/Nodus/releases/latest/download/"
        assert requested == [latest + "latest.json", latest + "latest.json.sig"]

    @pytest.mark.parametrize(
        "site",
        [
            release_site(MANIFEST, signature=signature_of(MANIFEST, OTHER_KEY)),
            release_site(MANIFEST, signature=b"<html>Not Found</html>"),
            release_site(
                MANIFEST.replace(b'"ab"', b'"cd"'),
                signature=signature_of(MANIFEST, RELEASE_TEST_KEY),
            ),
        ],
        ids=["another-key", "no-signature", "changed"],
    )
    def test_a_release_not_signed_by_the_publisher_is_never_offered(self, site):
        assert UpdateService("0.2.0", site).check() == UpdateCheck(retry_in=RETRY_AFTER_FAILURE)

    def test_a_release_without_its_signature_file_is_never_offered(self):
        def fetch(url):
            if url.endswith(".sig"):
                raise OSError("HTTP Error 404: Not Found")
            return MANIFEST

        assert UpdateService("0.2.0", fetch).check() == UpdateCheck(retry_in=RETRY_AFTER_FAILURE)


class FakeGitHub:
    """``gh`` as ``release_key`` runs it, on a release left as a draft by the workflow."""

    def __init__(self, manifest: bytes = MANIFEST, draft: bool = True) -> None:
        self.manifest = manifest
        self.draft = draft
        self.uploaded: bytes | None = None
        self.commands: list[list[str]] = []

    def __call__(self, arguments: list[str]) -> bytes:
        self.commands.append(arguments)
        match arguments[:2]:
            case ["release", "view"]:
                return json.dumps({"isDraft": self.draft}).encode()
            case ["release", "download"]:
                return self.manifest
            case ["release", "upload"]:
                path = next(a for a in arguments if a.endswith(".sig"))
                with open(path, "rb") as file:
                    self.uploaded = file.read()
                return b""
            case ["release", "edit"]:
                self.draft = False
                return b""
        raise AssertionError(arguments)


class TestReleaseKeyScript:
    def test_a_new_key_is_saved_encrypted_and_reads_back_with_its_passphrase(self, tmp_path):
        path = tmp_path / "release_key.pem"

        public = release_key.create_key(path, "una frase larga")

        assert b"ENCRYPTED" in path.read_bytes()
        assert public_key_text(release_key.load_key(path, "una frase larga")) == public
        with pytest.raises(ValueError):
            release_key.load_key(path, "otra frase")

    def test_an_existing_key_is_never_overwritten(self, tmp_path):
        path = tmp_path / "release_key.pem"
        release_key.create_key(path, "una frase larga")
        before = path.read_bytes()

        with pytest.raises(FileExistsError):
            release_key.create_key(path, "una frase larga")
        assert path.read_bytes() == before

    def test_signing_uploads_a_signature_nodus_accepts_and_publishes(self):
        github = FakeGitHub()

        release_key.sign_release("v0.3.0", RELEASE_TEST_KEY, github, confirm=lambda _q: True)

        assert github.uploaded is not None
        assert verified(MANIFEST, github.uploaded) == MANIFEST
        assert not github.draft

    def test_without_confirmation_the_release_stays_a_draft(self):
        github = FakeGitHub()

        release_key.sign_release("v0.3.0", RELEASE_TEST_KEY, github, confirm=lambda _q: False)

        assert github.uploaded is not None and github.draft

    @pytest.mark.parametrize(
        ("github", "key"),
        [
            (FakeGitHub(draft=False), RELEASE_TEST_KEY),  # already out, unsigned
            (FakeGitHub(manifest=manifest_answer("0.4.0")), RELEASE_TEST_KEY),  # another version
            (FakeGitHub(), OTHER_KEY),  # a key Nodus does not trust
        ],
        ids=["published", "other-version", "untrusted-key"],
    )
    def test_it_stops_before_uploading_anything_wrong(self, github, key):
        with pytest.raises(release_key.SigningError):
            release_key.sign_release("v0.3.0", key, github, confirm=lambda _q: True)

        assert github.uploaded is None
        assert all(command[1] not in ("upload", "edit") for command in github.commands)
