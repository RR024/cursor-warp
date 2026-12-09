import base64
import hashlib
import hmac
import json
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def derive_key(token: str, client_nonce: str, server_nonce: str) -> bytes:
    message = f"edgebridge-v2:session:{client_nonce}:{server_nonce}".encode()
    return hmac.new(token.encode(), message, hashlib.sha256).digest()


def handshake_proof(
    token: str, role: str, client_nonce: str, server_nonce: str, device_id: str
) -> str:
    message = f"edgebridge-v2:{role}:{client_nonce}:{server_nonce}:{device_id}".encode()
    return hmac.new(token.encode(), message, hashlib.sha256).hexdigest()


def encrypt_message(key: bytes, message: dict) -> dict:
    iv = secrets.token_bytes(12)
    ciphertext = AESGCM(key).encrypt(iv, json.dumps(message).encode(), None)
    return {"t": "secure", "iv": base64.b64encode(iv).decode(),
            "data": base64.b64encode(ciphertext).decode()}


def decrypt_message(key: bytes, message: dict) -> dict:
    iv = base64.b64decode(message["iv"])
    data = base64.b64decode(message["data"])
    return json.loads(AESGCM(key).decrypt(iv, data, None))
