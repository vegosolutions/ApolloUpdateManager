import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import requests

from apollo_manager.core import ApolloUpdater, Settings, UpdatesPaused, write_json_atomic


class FallbackSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "config.json"
        self.old = "https://old.example/dms.zip"
        self.new = "https://new.example/dms.zip"
        Settings(url_config_remota="https://central.example/config.json",
                 url_fallback=self.old, intervalo_minutos=90).save(self.path)
        self.response = Mock(url="https://central.example/config.json", content=b"{}")
        self.response.json.return_value = {"versao": "5.20", "url": self.new, "ativo": True}
        self.session = Mock()
        self.session.get.return_value = self.response
        self.manager = ApolloUpdater(self.path, session=self.session)

    def test_valid_central_updates_persisted_fallback_and_survives_offline(self):
        self.assertEqual(self.manager.resolve_source(), ("5.20", self.new, "servidor"))
        saved = Settings.load(self.path)
        self.assertEqual(saved.url_fallback, self.new)
        self.assertEqual(saved.intervalo_minutos, 90)
        self.session.get.side_effect = requests.Timeout()
        restarted = ApolloUpdater(self.path, session=self.session)
        self.assertEqual(restarted.resolve_source(), ("5.20", self.new, "cache local"))
        self.assertEqual(Settings.load(self.path).url_fallback, self.new)

    def test_invalid_or_paused_central_does_not_replace_fallback(self):
        self.response.json.return_value = {"versao": "5.20", "url": "file:///bad.zip"}
        self.manager.resolve_source()
        self.assertEqual(Settings.load(self.path).url_fallback, self.old)
        self.response.json.return_value = {"ativo": False, "versao": "5.20", "url": self.new}
        with self.assertRaises(UpdatesPaused):
            self.manager.resolve_source()
        self.assertEqual(Settings.load(self.path).url_fallback, self.old)

    def test_existing_cache_repairs_legacy_fallback_offline(self):
        write_json_atomic(self.path.parent / "config_remota_cache.json",
                          {"versao": "5.20", "url": self.new})
        self.session.get.side_effect = requests.Timeout()
        self.manager.resolve_source()
        self.assertEqual(Settings.load(self.path).url_fallback, self.new)
