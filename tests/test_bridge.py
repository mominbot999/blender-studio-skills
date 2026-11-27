#!/usr/bin/env python3
"""Bridge test without a GUI: start bridge.py in-process, drive its main-thread timer manually,
and check that valid tokens run code, errors come back as tracebacks, and wrong tokens are rejected."""
import json
import socket
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "blender-core" / "scripts"))
import bridge  # noqa: E402  (starts listening)
import send    # noqa: E402

res = {}


def client():
    time.sleep(0.3)
    res["ok"] = send.send("import bpy; print(len(bpy.data.objects) >= 0)")
    res["err"] = send.send("raise ValueError('boom')")
    with socket.create_connection(("127.0.0.1", bridge.PORT)) as s:
        s.sendall((json.dumps({"token": "nope", "code": "print(1)"}) + "\n").encode())
        res["bad"] = json.loads(s.recv(4096).decode())


t = threading.Thread(target=client)
t.start()
deadline = time.time() + 20
while t.is_alive() and time.time() < deadline:
    bridge._run_on_main_thread()
    time.sleep(0.02)
bridge.bridge_stop()

assert res["ok"]["ok"] and "True" in res["ok"]["stdout"], res["ok"]
assert not res["err"]["ok"] and "ValueError: boom" in res["err"]["error"], res["err"]
assert res["bad"] == {"ok": False, "error": "invalid token"}, res["bad"]
assert not send.TOKEN_FILE.exists(), "token file should be removed on stop"
print("bridge test passed")
