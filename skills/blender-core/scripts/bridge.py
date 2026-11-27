"""Live bridge: lets an agent run Python inside your open Blender session (so you watch the scene being built).

Start it inside Blender: Scripting tab → open this file → Run Script.  Stop it: run `bridge_stop()` in the
Python console, or close Blender.

Security:
  * listens on 127.0.0.1 only (never reachable from the network);
  * every request must carry a random token, written to ~/.blender_bridge_token (user-only permissions)
    each time the bridge starts — other local programs can't send code without reading your home folder;
  * code runs on Blender's main thread, one request at a time, with a time limit for the reply.

Protocol: one JSON object per connection, newline-terminated:
  {"token": "...", "code": "python source"}  →  {"ok": true/false, "stdout": "...", "error": "traceback or null"}
Use send.py as the client.
"""
import io
import json
import os
import queue
import secrets
import socket
import stat
import sys
import threading
import traceback
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

import bpy

HOST, PORT = "127.0.0.1", int(os.environ.get("BLENDER_BRIDGE_PORT", "9876"))
TOKEN_FILE = Path.home() / ".blender_bridge_token"
_jobs: "queue.Queue[tuple[str, queue.Queue]]" = queue.Queue()
_state = {"server": None, "running": False}
_namespace = {"bpy": bpy, "__name__": "__bridge__"}


def _write_token() -> str:
    token = secrets.token_urlsafe(24)
    TOKEN_FILE.write_text(token, encoding="utf-8")
    try:
        os.chmod(TOKEN_FILE, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    return token


def _run_on_main_thread():
    """bpy.app.timers callback: execute queued code with stdout captured."""
    while not _jobs.empty():
        code, reply = _jobs.get()
        out = io.StringIO()
        ok, err = True, None
        try:
            with redirect_stdout(out), redirect_stderr(out):
                exec(compile(code, "<bridge>", "exec"), _namespace)
        except Exception:
            ok, err = False, traceback.format_exc()
        reply.put({"ok": ok, "stdout": out.getvalue()[-200_000:], "error": err})
    return 0.05 if _state["running"] else None


def _serve(token: str):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, PORT))
    srv.listen(4)
    srv.settimeout(0.5)
    _state["server"] = srv
    while _state["running"]:
        try:
            conn, _ = srv.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        with conn:
            conn.settimeout(10)
            data = b""
            try:
                while not data.endswith(b"\n") and len(data) < 20_000_000:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                req = json.loads(data.decode("utf-8"))
            except Exception as e:
                conn.sendall((json.dumps({"ok": False, "error": f"bad request: {e}"}) + "\n").encode())
                continue
            if not secrets.compare_digest(str(req.get("token", "")), token):
                conn.sendall((json.dumps({"ok": False, "error": "invalid token"}) + "\n").encode())
                continue
            reply: queue.Queue = queue.Queue()
            _jobs.put((req.get("code", ""), reply))
            try:
                res = reply.get(timeout=float(req.get("timeout", 600)))
            except queue.Empty:
                res = {"ok": False, "error": "timed out waiting for Blender (still running in the background)"}
            conn.settimeout(None)
            conn.sendall((json.dumps(res) + "\n").encode())
    srv.close()


def bridge_start():
    if _state["running"]:
        print("[bridge] already running")
        return
    token = _write_token()
    _state["running"] = True
    threading.Thread(target=_serve, args=(token,), daemon=True).start()
    bpy.app.timers.register(_run_on_main_thread, persistent=True)
    print(f"[bridge] listening on {HOST}:{PORT} — token in {TOKEN_FILE}")


def bridge_stop():
    _state["running"] = False
    if _state["server"]:
        try:
            _state["server"].close()
        except OSError:
            pass
    try:
        TOKEN_FILE.unlink()
    except OSError:
        pass
    print("[bridge] stopped")


sys.modules["__main__"].bridge_stop = bridge_stop  # callable from the Python console
bridge_start()
