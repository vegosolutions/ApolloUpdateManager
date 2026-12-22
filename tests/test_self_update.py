import base64
import hashlib
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from apollo_manager.self_update import (canonical_metadata, validate_metadata, update_cache,
                                        cached_metadata, extract_verified, is_newer)


class SelfUpdateTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Troca exclusiva do Windows")
    def test_helper_runs_outside_installation_directory(self):
        from apollo_manager.self_update import launch_self_update
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            install = root / "install"
            install.mkdir()
            manager = Mock(data_dir=root / "data", config_path=root / "data/config.json")
            manager.data_dir.mkdir()
            def prepare(session, meta, work, public):
                stage = work / "stage"
                stage.mkdir(parents=True)
                return stage
            with patch("apollo_manager.self_update.sys.frozen", True, create=True), \
                 patch("apollo_manager.self_update.sys.executable", str(install / "ApolloUpdateManager.exe")), \
                 patch("apollo_manager.self_update.public_key", return_value=b"x" * 32), \
                 patch("apollo_manager.self_update.cached_metadata", return_value={"versao": "99.0.0"}), \
                 patch("apollo_manager.self_update.prepare_update", side_effect=prepare), \
                 patch("apollo_manager.self_update.subprocess.Popen") as start:
                self.assertTrue(launch_self_update(manager))
                cwd = Path(start.call_args.kwargs["cwd"])
                self.assertTrue(cwd.is_relative_to(manager.data_dir))
                self.assertFalse(cwd.is_relative_to(install))

    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.meta = {"versao": "1.1.0", "url": "https://example.org/a.zip",
                     "sha256": hashlib.sha256(b"zip").hexdigest()}
        self.meta["assinatura"] = base64.b64encode(
            self.key.sign(canonical_metadata(self.meta))).decode()

    def test_signature_binds_url_and_hash(self):
        self.assertEqual(validate_metadata(self.meta, self.public), self.meta)
        with self.assertRaises(ValueError):
            validate_metadata({**self.meta, "url": "https://other.org/a.zip"}, self.public)

    def test_invalid_metadata_does_not_replace_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "aum.json"
            update_cache(path, self.meta, self.public)
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                update_cache(path, {**self.meta, "sha256": "0" * 64}, self.public)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(cached_metadata(path, self.public), self.meta)

    def test_numeric_versions_do_not_downgrade(self):
        self.assertTrue(is_newer("1.10.0", "1.9.9"))
        self.assertFalse(is_newer("1.0.0", "1.1.0"))
        self.assertFalse(is_newer("1.1", "1.1.0"))

    def test_extract_rejects_traversal_and_wrong_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "update.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("../escape.txt", "bad")
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                extract_verified(archive, root / "stage", {"sha256": "0" * 64})
            with self.assertRaises(ValueError):
                extract_verified(archive, root / "stage", {"sha256": digest})
            self.assertFalse((root / "escape.txt").exists())

    def test_extract_valid_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "update.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("ApolloUpdateManager.exe", b"test")
                z.writestr("aum-release.json", '{"versao":"1.1.0"}')
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            extract_verified(archive, root / "stage", {"sha256": digest, "versao": "1.1.0"})
            self.assertTrue((root / "stage" / "ApolloUpdateManager.exe").is_file())

    def test_central_caches_aum_independently_from_dms(self):
        from apollo_manager.core import ApolloUpdater, Settings
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            settings = Settings(url_config_remota="https://example.org/config.json")
            settings.save(path)
            response = Mock(url=settings.url_config_remota, content=b"{}")
            response.json.return_value = {"versao": "5.19", "url": "https://example.org/dms.zip",
                                          "aum": self.meta}
            session = Mock()
            session.get.return_value = response
            manager = ApolloUpdater(path, session=session)
            with patch("apollo_manager.self_update.public_key", return_value=self.public):
                manager.resolve_source()
                cache = Path(tmp) / "aum_remoto_cache.json"
                self.assertEqual(cached_metadata(cache, self.public), self.meta)
                response.json.return_value["aum"] = {**self.meta, "assinatura": "bad"}
                manager.resolve_source()
                self.assertEqual(cached_metadata(cache, self.public), self.meta)


if __name__ == "__main__":
    unittest.main()
