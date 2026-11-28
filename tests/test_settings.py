import json
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from agentmanager.secrets import SecretStore
from agentmanager.settings import AppSettings, SettingsStore, SettingsError


class SettingsTests(unittest.TestCase):
    def test_missing_settings_use_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = SettingsStore(root / "settings.json", SecretStore(root / "secret.dat"))
            settings, key = store.load()
            self.assertEqual(settings.base_url, "")
            self.assertIsNone(key)

    def test_saved_settings_file_never_contains_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = SettingsStore(root / "settings.json", SecretStore(root / "secret.dat"))
            settings = AppSettings(base_url="https://example.com/v1", model="model-a", remember_key=True)
            store.save(settings, "sk-test-secret")
            text = store.path.read_text(encoding="utf-8")
            self.assertNotIn("sk-test-secret", text)
            self.assertNotIn("api_key", text)
            loaded, key = store.load()
            self.assertEqual(loaded.model, "model-a")
            self.assertEqual(key, "sk-test-secret")

    def test_disabling_remember_clears_saved_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            secret_store = SecretStore(root / "secret.dat")
            store = SettingsStore(root / "settings.json", secret_store)
            store.save(AppSettings(remember_key=True), "sk-test-secret")
            store.save(AppSettings(remember_key=False), "sk-test-secret")
            self.assertFalse(secret_store.path.exists())
            self.assertIsNone(store.load()[1])

    def test_corrupt_settings_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "settings.json"
            path.write_text("not json", encoding="utf-8")
            store = SettingsStore(path, SecretStore(root / "secret.dat"))
            with self.assertRaises(SettingsError):
                store.load()

    def test_unknown_setting_is_rejected(self):
        with self.assertRaises(ValidationError):
            AppSettings.model_validate({"api_key": "not-allowed"})


if __name__ == "__main__":
    unittest.main()
