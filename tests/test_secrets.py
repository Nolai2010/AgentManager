import os
import tempfile
import unittest
from pathlib import Path

import agentmanager.secrets as secrets


@unittest.skipUnless(os.name == "nt", "DPAPI 仅在 Windows 可用")
class SecretStoreTests(unittest.TestCase):
    def test_dpapi_round_trip(self):
        encrypted = secrets.protect_secret("sk-test-secret")
        self.assertNotIn(b"sk-test-secret", encrypted)
        self.assertEqual(secrets.unprotect_secret(encrypted), "sk-test-secret")

    def test_store_file_never_contains_plaintext(self):
        with tempfile.TemporaryDirectory() as directory:
            store = secrets.SecretStore(Path(directory) / "secret.dat")
            store.save("sk-test-secret")
            content = store.path.read_bytes()
            self.assertNotIn(b"sk-test-secret", content)
            self.assertEqual(store.load(), "sk-test-secret")

    def test_missing_store_returns_none(self):
        with tempfile.TemporaryDirectory() as directory:
            store = secrets.SecretStore(Path(directory) / "missing.dat")
            self.assertIsNone(store.load())
            store.clear()
            self.assertFalse(store.path.exists())


if __name__ == "__main__":
    unittest.main()
