#!/usr/bin/env python3
"""Fake phone for testing the PC agent without Android.

Usage: python mock_phone.py <token> [host:port]

Prints every event the agent sends. After control is handed over, push the
mouse around on the PC, then press Enter in this terminal to hand control
back (simulates pushing the phone cursor past its left edge).
"""
import asyncio
import base64
import hmac
import json
import secrets
from pathlib import Path
import sys

import websockets
from protocol import decrypt_message, derive_key, encrypt_message, handshake_proof


async def main():
    token = sys.argv[1]
    host = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1:8765"
    async with websockets.connect(f"ws://{host}") as ws:
        nonce = secrets.token_hex(16)
        device_id = "mock-phone"
        await ws.send(json.dumps({"t": "hello", "nonce": nonce,
                                   "device_id": device_id, "w": 1080, "h": 2400}))
        challenge = json.loads(await ws.recv())
        if challenge.get("t") != "challenge":
            raise RuntimeError("PC did not send an authentication challenge")
        server_nonce = challenge["server_nonce"]
        await ws.send(json.dumps({
            "t": "auth",
            "proof": handshake_proof(token, "client", nonce, server_nonce, device_id),
        }))
        session = json.loads(await ws.recv())
        if session.get("t") != "session":
            raise RuntimeError("PC rejected the pairing token")
        expected_proof = handshake_proof(
            token, "server", nonce, server_nonce, device_id
        )
        if not hmac.compare_digest(session.get("proof", ""), expected_proof):
            raise RuntimeError("PC authentication failed")
        server_nonce = session["server_nonce"]
        key = derive_key(token, nonce, server_nonce)

        def decrypt(packet):
            return decrypt_message(key, packet)

        def send(message):
            return ws.send(json.dumps(encrypt_message(key, message)))

        async def reader():
            async for raw in ws:
                message = decrypt(json.loads(raw))
                if message.get("t") == "file":
                    path = Path("Downloads") / Path(message.get("name", "received.bin")).name
                    path.parent.mkdir(exist_ok=True)
                    path.write_bytes(base64.b64decode(message["data"]))
                    print("PC -> file", path)
                else:
                    print("PC ->", raw)

        async def trigger():
            loop = asyncio.get_running_loop()
            while True:
                await loop.run_in_executor(None, sys.stdin.readline)
                await send({"t": "leave", "y": 0.3})
                print("phone -> leave (y=0.3)")

        await asyncio.gather(reader(), trigger())


asyncio.run(main())
