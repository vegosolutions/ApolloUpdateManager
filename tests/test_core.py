import io
import tempfile
import threading
import time
import unittest
import requests
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from apollo_manager.core import (
    ApolloUpdater, RemoteInfo, Settings, UpdatesPaused, older_package, unchanged, write_json_atomic
)


def make_zip(name="arquivo.txt", text="conteudo"):  # tiny fixture, nunca ZIP real da Linx
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", compression=zipfile.ZIP_DEFLATED) as f:
        f.writestr(name, text)
    return bio.getvalue()


class State:
    content = make_zip(text="atualizacao A")
    etag = '"A"'
    modified = "Mon, 19 Oct 2026 13:12:18 GMT"
    ranged = 0
    full = 0
    sent = 0
    central_up = True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_HEAD(self):
        self._reply(True)

    def do_GET(self):
        if self.path == "/central.json":
            if not State.central_up:
                self.send_error(503)
                return
            content = ('{"versao":"5.19", "url":"http://127.0.0.1:' + str(self.server.server_port) + '/download.zip", "ativo":true}').encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return
        self._reply(False)

    def _reply(self, head):
        data = State.content
        offset = 0
        ranged = False
        if self.path != "/download.zip":
            self.send_error(404)
            return
        req_range = self.headers.get("Range")
        if req_range and req_range.startswith("bytes="):
            validator = self.headers.get("If-Range")
            if not validator or validator == State.etag:
                ranged = True
                offset = int(req_range[6:].split("-")[0])
                State.ranged += 1
        self.send_response(206 if ranged else 200)
        if ranged:
            self.send_header("Content-Range", f"bytes {offset}-{len(data)-1}/{len(data)}")
        else:
            State.full += 1
        self.send_header("Content-Length", str(len(data) - offset))
        self.send_header("ETag", State.etag)
        self.send_header("Last-Modified", State.modified)
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        if not head:
            self.wfile.write(data[offset:])
            State.sent += len(data) - offset


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        State.content, State.etag = make_zip(text="atualizacao A"), '"A"'
        State.ranged = State.full = State.sent = 0
        State.modified = "Mon, 19 Oct 2026 13:12:18 GMT"
        State.central_up = True
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / "data" / "config.json"
        self.destination = self.root / "Apollo" / "Atualiza"
        s = Settings(
            destino=str(self.destination),
            url_config_remota=f"http://127.0.0.1:{self.server.server_port}/central.json",
            url_fallback=f"http://127.0.0.1:{self.server.server_port}/download.zip",
            hosts_download_permitidos=["127.0.0.1"],
            destino_exclusivo_confirmado=True,
        )
        with patch("apollo_manager.core._url_allowed", return_value=True):
            # test harness usa HTTP local, produção exige HTTPS
            s.url_config_remota = ""
            s.save(self.config)
        self.s = s
        self.mgr = ApolloUpdater(self.config)
        self.patcher = patch("apollo_manager.core._url_allowed", return_value=True)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_download_publish_and_same_etag_skip(self):
        outcome = self.mgr.run()
        self.assertIn("ATUALIZADO", outcome)
        self.assertEqual((self.destination / "arquivo.txt").read_text(), "atualizacao A")
        sent = State.sent
        outcome = self.mgr.run()
        self.assertIn("SEM_ALTERACAO", outcome)
        self.assertEqual(State.sent, sent)
        self.assertTrue(self.mgr.state()["ultimo_sucesso"]["sha256_local"])

    def test_new_etag_same_url_downloads_again_and_keeps_backup(self):
        self.mgr.run()
        State.content = make_zip(text="atualizacao B")
        State.etag = '"B"'
        State.modified = "Mon, 19 Oct 2026 15:12:18 GMT"
        self.assertIn("ATUALIZADO", self.mgr.run())
        self.assertEqual((self.destination / "arquivo.txt").read_text(), "atualizacao B")
        backup = self.destination.parent / ".Atualiza.apollo-backup"
        self.assertEqual((backup / "arquivo.txt").read_text(), "atualizacao A")

    def test_resume_if_range(self):
        self.s.destino_exclusivo_confirmado = True
        url = self.s.url_fallback
        remote = self.mgr.head("desconhecida", url)
        part = self.mgr.cache_dir / "pacote.zip.part"
        part.parent.mkdir(parents=True, exist_ok=True)
        offset = 20
        part.write_bytes(State.content[:offset])
        write_json_atomic(self.mgr.cache_dir / "pacote.part.json", remote.to_dict())
        self.assertIn("ATUALIZADO", self.mgr.run())
        self.assertEqual(State.sent, len(State.content) - offset)
        self.assertGreater(State.ranged, 0)

    def test_zip_slip_and_symlink_rejected(self):
        evil = self.root / "evil.zip"
        evil.write_bytes(make_zip(name="../outside.txt"))
        with self.assertRaises(ValueError):
            self.mgr._extract(evil, self.root / "stage")
        self.assertFalse((self.root / "outside.txt").exists())

    def test_publishing_requires_confirmation(self):
        self.s.destino_exclusivo_confirmado = False
        with patch("apollo_manager.core._url_allowed", return_value=True):
            self.s.save(self.config)
        with self.assertRaises(PermissionError):
            self.mgr.run()
        self.assertFalse(self.destination.exists())

    def test_cached_zip_reused_after_deployment_error(self):
        with patch.object(self.mgr, "_deploy", side_effect=OSError("Pasta em uso")):
            with self.assertRaisesRegex(OSError, "Pasta em uso"):
                self.mgr.run()
        transferred = State.sent
        self.assertGreater(transferred, 0)
        self.assertIn("ATUALIZADO", self.mgr.run())
        self.assertEqual(State.sent, transferred, "Não deve baixar o mesmo ZIP novamente")

    def test_missing_destination_not_treated_as_up_to_date(self):
        self.mgr.run()
        import shutil
        shutil.rmtree(self.destination)
        self.assertIn("ATUALIZADO", self.mgr.run())
        self.assertEqual((self.destination / "arquivo.txt").read_text(), "atualizacao A")

    def test_wrong_range_validator_makes_server_return_full(self):
        remote = self.mgr.head("desconhecida", self.s.url_fallback)
        part = self.mgr.cache_dir / "pacote.zip.part"
        part.parent.mkdir(parents=True, exist_ok=True)
        part.write_bytes(State.content[:20])
        write_json_atomic(self.mgr.cache_dir / "pacote.part.json", remote.to_dict())
        State.etag = '"B"'
        State.modified = "Mon, 19 Oct 2026 15:12:18 GMT"
        with self.assertRaisesRegex(RuntimeError, "ETag mudou"):
            self.mgr._download(remote)
        self.assertFalse(part.exists())

    def test_remote_config_cached_when_control_server_offline(self):
        from unittest.mock import Mock
        self.mgr.settings.url_config_remota = "https://config.empresa.example/apollo.json"
        fake_response = Mock()
        fake_response.url = "https://config.empresa.example/apollo.json"
        fake_response.content = b'{"versao":"5.20"}'
        fake_response.json.return_value = {
            "versao": "5.20",
            "url": "https://ob-wzsp05.winov.com.br/Versoes/v5.20/zip.zip",
            "ativo": True,
        }
        self.mgr.session.get = Mock(return_value=fake_response)
        version, address, origin = self.mgr.resolve_source()
        self.assertEqual((version, origin), ("5.20", "servidor"))
        import requests
        self.mgr.session.get.side_effect = requests.Timeout("VPN offline")
        version, address2, origin = self.mgr.resolve_source()
        self.assertEqual((version, origin), ("5.20", "cache local"))
        self.assertEqual(address, address2)

    def test_remote_pause_must_not_use_old_cached_url(self):
        from unittest.mock import Mock
        self.mgr.settings.url_config_remota = "https://config.empresa.example/apollo.json"
        fake_response = Mock()
        fake_response.url = self.mgr.settings.url_config_remota
        fake_response.content = b'{"ativo":false}'
        fake_response.json.return_value = {"ativo": False}
        self.mgr.session.get = Mock(return_value=fake_response)
        with self.assertRaises(UpdatesPaused):
            self.mgr.resolve_source()

    def test_older_metadata(self):
        a = RemoteInfo("5.19", "https://a", '"A"', "Mon, 19 Oct 2026 13:12:18 GMT", 50, True)
        previous = a.to_dict()
        self.assertTrue(unchanged(a, previous))
        self.assertFalse(older_package(a, previous))
        b = RemoteInfo("5.18", "https://b", '"B"', "Mon, 19 Oct 2026 15:12:18 GMT", 51, True)
        self.assertTrue(older_package(b, previous))


    def test_installed_manifest_fast_validation_and_repair_without_redownload(self):
        self.assertIn("ATUALIZADO", self.mgr.run())
        self.assertTrue(self.mgr.manifest_path.exists())
        transferred = State.sent
        (self.destination / "arquivo.txt").unlink()
        result = self.mgr.run(check_only=True)
        self.assertIn("ARQUIVOS_LOCAIS_INVALIDOS", result)
        self.assertIn("ATUALIZADO", self.mgr.run())
        self.assertEqual(State.sent, transferred)
        self.assertEqual((self.destination / "arquivo.txt").read_text(), "atualizacao A")

    def test_same_size_tampering_requires_deep_audit(self):
        self.mgr.run()
        (self.destination / "arquivo.txt").write_text("atualizacao B")
        self.assertIn("SEM_ALTERACAO", self.mgr.run(check_only=True))
        self.assertIn("INTEGRIDADE_FALHOU", self.mgr.audit())
        self.assertIn("ARQUIVOS_LOCAIS_INVALIDOS", self.mgr.run(check_only=True))
        # Não há transferência de ZIP, pois segue cacheado.
        amount = State.sent
        self.assertIn("ATUALIZADO", self.mgr.run())
        self.assertEqual(State.sent, amount)
        self.assertIn("INTEGRIDADE_OK", self.mgr.audit())

    def test_legacy_install_can_migrate_manifest_without_download(self):
        self.mgr.run()
        amount = State.sent
        self.mgr.manifest_path.unlink()
        self.assertIn("SEM_ALTERACAO", self.mgr.run(check_only=True))
        self.assertTrue(self.mgr.manifest_path.exists())
        self.assertEqual(State.sent, amount)
        self.assertIn("INTEGRIDADE_OK", self.mgr.audit())

    def test_missing_cache_and_manifest_triggers_repair(self):
        self.mgr.run()
        self.mgr.manifest_path.unlink()
        (self.mgr.cache_dir / "pacote.zip").unlink()
        self.assertIn("VALIDACAO_LOCAL_PENDENTE", self.mgr.run(check_only=True))
        self.assertIn("ATUALIZADO", self.mgr.run())
        self.assertIn("INTEGRIDADE_OK", self.mgr.audit())

    def test_rollback_restores_old_and_prevents_auto_reinstall(self):
        self.mgr.run()
        State.content = make_zip(text="atualizacao B")
        State.etag = '"B"'
        State.modified = "Mon, 19 Oct 2026 15:12:18 GMT"
        self.mgr.run()
        self.assertEqual((self.destination / "arquivo.txt").read_text(), "atualizacao B")
        self.assertIn("RESTAURADO", self.mgr.rollback())
        self.assertEqual((self.destination / "arquivo.txt").read_text(), "atualizacao A")
        transferred = State.sent
        self.assertIn("ROLLBACK_BLOQUEADO", self.mgr.run())
        self.assertEqual(State.sent, transferred)
        # Publicação seguinte (ETag novo) desbloqueia atualização automática.
        State.content = make_zip(text="atualizacao C")
        State.etag = '"C"'
        State.modified = "Mon, 19 Oct 2026 17:12:18 GMT"
        self.assertIn("ATUALIZADO", self.mgr.run())
        self.assertEqual((self.destination / "arquivo.txt").read_text(), "atualizacao C")

    def test_rollback_verifies_previous_files(self):
        self.mgr.run()
        State.content = make_zip(text="atualizacao B")
        State.etag = '"B"'
        State.modified = "Mon, 19 Oct 2026 15:12:18 GMT"
        self.mgr.run()
        backup = self.destination.parent / ".Atualiza.apollo-backup"
        (backup / "arquivo.txt").unlink()
        with self.assertRaisesRegex(RuntimeError, "Backup inválido"):
            self.mgr.rollback()
        self.assertEqual((self.destination / "arquivo.txt").read_text(), "atualizacao B")

    def test_previous_manifest_is_migrated_before_cache_changes(self):
        self.mgr.run()
        self.mgr.manifest_path.unlink()  # simula migração da v0.1 na chegada de nova revisão
        State.content = make_zip(text="atualizacao B")
        State.etag = '"B"'
        State.modified = "Mon, 19 Oct 2026 15:12:18 GMT"
        self.mgr.run()
        self.assertTrue(self.mgr.backup_manifest_path.exists())
        self.assertIn("RESTAURADO", self.mgr.rollback())
        self.assertEqual((self.destination / "arquivo.txt").read_text(), "atualizacao A")

    def test_download_retry_only_for_network_interruptions(self):
        from unittest.mock import Mock
        self.mgr._download = Mock(side_effect=[requests.ConnectionError("rede caiu"), (Path("X"), "OK")])
        info = self.mgr.head("5.19", self.s.url_fallback)
        with patch("apollo_manager.core.time.sleep") as sleep:
            self.assertEqual(self.mgr._download_with_retries(info), (Path("X"), "OK"))
        self.assertEqual(self.mgr._download.call_count, 2)
        sleep.assert_called_once()

    def test_log_rotation_preserves_three_versions(self):
        self.mgr.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.mgr.log_path.write_bytes(b"X" * (5 * 1024 * 1024))
        self.mgr.log("nova mensagem")
        self.assertTrue((self.mgr.log_path.parent / "historico.log.1").exists())
        self.assertIn("nova mensagem", self.mgr.log_path.read_text())

    def test_cleanup_only_abandoned_stages(self):
        old = self.destination.parent / ".Atualiza.apollo-stage-aaaaaaaa"
        other = self.destination.parent / ".Atualiza.apollo-stage-invalido"
        old.mkdir(parents=True)
        other.mkdir(parents=True)
        import os
        os.utime(old, (time.time() - 72 * 3600, time.time() - 72 * 3600))
        self.mgr._cleanup_stale_stages(self.destination)
        self.assertFalse(old.exists())
        self.assertTrue(other.exists())


class FinalInstallPathsTest(unittest.TestCase):
    def test_new_windows_install_uses_local_appdata(self):
        from apollo_manager.core import windows_data_dir
        with tempfile.TemporaryDirectory() as p:
            root = Path(p)
            self.assertEqual(windows_data_dir(root / 'ProgramData', root / 'LocalAppData'),
                             root / 'LocalAppData' / 'ApolloUpdateManager')

    def test_existing_pilot_config_is_preserved(self):
        from apollo_manager.core import windows_data_dir
        with tempfile.TemporaryDirectory() as p:
            root = Path(p)
            previous = root / 'ProgramData' / 'ApolloUpdateManager'
            previous.mkdir(parents=True)
            (previous / 'config.json').write_text('{}', encoding='utf-8')
            self.assertEqual(windows_data_dir(root / 'ProgramData', root / 'LocalAppData'), previous)


class DownloadHostsTest(unittest.TestCase):
    def test_download_urls_do_not_require_host_allowlist(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'config.json'
            write_json_atomic(config, {'hosts_download_permitidos': ['ob-wzsp05.winov.com.br']})
            for settings in (Settings(), Settings.load(config)):
                settings.hosts_download_permitidos = []
                for url in ('https://distribuicao.blob.core.windows.net/pacote.zip',
                            'https://outro.example/arquivo.zip', 'http://localhost:8080/pacote.zip'):
                    settings.url_fallback = url
                    settings.save(config)
                    self.assertEqual(Settings.load(config).url_fallback, url)
                for invalid in ('', 'arquivo.zip', 'file:///pacote.zip', 'https://'):
                    settings.url_fallback = invalid
                    with self.assertRaises(ValueError):
                        settings.validate()


if __name__ == "__main__":
    unittest.main()
