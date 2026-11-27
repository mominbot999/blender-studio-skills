#!/usr/bin/env python3
"""Send Python to a running Blender bridge (start bridge.py inside Blender first).

    python send.py script.py                 # run a file
    python send.py -c "print(bpy.app.version_string)"
    python send.py --ping                    # check the bridge is up
    python send.py --render preview.png      # quick render of the current camera to a file (small, fast)

Exit code 0 on success, 1 if the code raised, 2 if the bridge isn't reachable.
"""
import argparse
import json
import os
import socket
import sys
from pathlib import Path

HOST, PORT = "127.0.0.1", int(os.environ.get("BLENDER_BRIDGE_PORT", "9876"))
TOKEN_FILE = Path.home() / ".blender_bridge_token"

RENDER_SNIPPET = """
import bpy
s = bpy.context.scene
old = (s.render.resolution_percentage, s.render.filepath)
s.render.resolution_percentage = {pct}
if s.render.engine == 'CYCLES':
    old_samples = s.cycles.samples; s.cycles.samples = min(s.cycles.samples, 32)
s.render.filepath = {path!r}
bpy.ops.render.render(write_still=True)
s.render.resolution_percentage, s.render.filepath = old
if s.render.engine == 'CYCLES':
    s.cycles.samples = old_samples
print('rendered', {path!r})
"""


def send(code: str, timeout: float = 600) -> dict:
    if not TOKEN_FILE.exists():
        raise ConnectionError(f"{TOKEN_FILE} not found — is bridge.py running inside Blender?")
    token = TOKEN_FILE.read_text(encoding="utf-8").strip()
    with socket.create_connection((HOST, PORT), timeout=10) as s:
        s.settimeout(timeout + 5)
        s.sendall((json.dumps({"token": token, "code": code, "timeout": timeout}) + "\n").encode())
        data = b""
        while not data.endswith(b"\n"):
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
    return json.loads(data.decode("utf-8"))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file", nargs="?")
    p.add_argument("-c", "--code")
    p.add_argument("--ping", action="store_true")
    p.add_argument("--render", metavar="PNG")
    p.add_argument("--percent", type=int, default=40, help="resolution % for --render")
    p.add_argument("--timeout", type=float, default=600)
    a = p.parse_args()

    if a.ping:
        code = "import bpy; print('Blender', bpy.app.version_string, '|', bpy.data.filepath or 'unsaved', '|', len(bpy.data.objects), 'objects')"
    elif a.render:
        code = RENDER_SNIPPET.format(pct=a.percent, path=str(Path(a.render).resolve()))
    elif a.code:
        code = a.code
    elif a.file:
        path = Path(a.file).resolve()
        code = f"__file__ = {str(path)!r}\nimport sys\nsys.argv = [__file__]\n" + path.read_text(encoding="utf-8")
    else:
        p.error("give a file, -c CODE, --ping or --render")
    try:
        res = send(code, a.timeout)
    except (ConnectionError, OSError) as e:
        print(f"bridge not reachable: {e}", file=sys.stderr)
        return 2
    if res.get("stdout"):
        print(res["stdout"], end="")
    if not res.get("ok"):
        print(res.get("error") or "error", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
