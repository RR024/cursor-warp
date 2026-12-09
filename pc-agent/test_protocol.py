import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import agent
from protocol import decrypt_message, derive_key, encrypt_message, handshake_proof


class ProtocolTests(unittest.TestCase):
    def test_handshake_proofs_are_bound_to_peer_and_session(self):
        token = "a" * 64
        proof = handshake_proof(token, "client", "client-nonce", "server-nonce", "phone")

        self.assertEqual(
            proof,
            handshake_proof(token, "client", "client-nonce", "server-nonce", "phone"),
        )
        self.assertNotEqual(
            proof,
            handshake_proof(token, "server", "client-nonce", "server-nonce", "phone"),
        )
        self.assertNotEqual(
            proof,
            handshake_proof(token, "client", "client-nonce", "other-nonce", "phone"),
        )
        self.assertNotEqual(
            proof,
            handshake_proof(token, "client", "client-nonce", "server-nonce", "other-phone"),
        )

    def test_session_keys_are_unique_per_nonce_pair(self):
        token = "b" * 64

        first = derive_key(token, "client-one", "server-one")

        self.assertEqual(len(first), 32)
        self.assertNotEqual(first, derive_key(token, "client-two", "server-one"))
        self.assertNotEqual(first, derive_key(token, "client-one", "server-two"))

    def test_application_messages_round_trip_with_session_key(self):
        key = derive_key("c" * 64, "client", "server")
        message = {"t": "move", "dx": 12, "dy": -3}

        encrypted = encrypt_message(key, message)

        self.assertEqual(decrypt_message(key, encrypted), message)

    def test_legacy_token_is_rotated_without_losing_device_records(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "edgebridge.json"
            original = {
                "token": "12345678",
                "trusted_devices": {"phone": {"last_seen": 1}},
                "revoked_devices": {"old-phone": {"revoked_at": 2}},
            }
            config.write_text(json.dumps(original))

            with patch.object(agent, "CONFIG", config):
                token = agent.load_token()

            self.assertRegex(token, re.compile(r"^[0-9a-f]{64}$"))
            updated = json.loads(config.read_text())
            self.assertEqual(updated["token"], token)
            self.assertEqual(updated["trusted_devices"], original["trusted_devices"])
            self.assertEqual(updated["revoked_devices"], original["revoked_devices"])


if __name__ == "__main__":
    unittest.main()
