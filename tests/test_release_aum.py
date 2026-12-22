import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from apollo_manager import __version__
from apollo_manager.self_update import validate_metadata
from empacotamento.release_aum import make_zip, make_metadata


class ReleaseTests(unittest.TestCase):
    def test_signed_release_round_trip(self):
        key = Ed25519PrivateKey.generate()
        public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dist = root / "app"
            dist.mkdir()
            (dist / "ApolloUpdateManager.exe").write_bytes(b"test")
            archive = root / "release.zip"
            make_zip(dist, archive, __version__)
            private = root / "test.pem"
            private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                  serialization.BestAvailableEncryption(b"test-password")))
            output = root / "aum.json"
            with patch("empacotamento.release_aum.password", return_value=b"test-password"), \
                 patch("empacotamento.release_aum.public_key", return_value=public):
                make_metadata(archive, __version__, "https://example.org/release.zip", private, output)
            meta = json.loads(output.read_text(encoding="utf-8"))["aum"]
            self.assertEqual(validate_metadata(meta, public), meta)
