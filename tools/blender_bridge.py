"""Blender MCP Socket Bridge Client for Content Factory.

Connects to Blender on localhost:9876 running official Blender Lab MCP extension.
Sends null-byte-delimited JSON execute requests.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import socket
import sys
import tempfile
from pathlib import Path
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 9876


class BlenderBridge:
    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, timeout: float = 60.0):
        self.host = host
        self.port = port
        self.timeout = timeout

    def execute(self, code: str, strict_json: bool = False) -> dict[str, Any]:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect((self.host, self.port))

        req = {
            "type": "execute",
            "code": code,
            "strict_json": strict_json
        }
        s.sendall(json.dumps(req).encode("utf-8") + b"\0")

        buf = bytearray()
        while b"\0" not in buf:
            chunk = s.recv(65536)
            if not chunk:
                break
            buf.extend(chunk)

        s.close()
        idx = buf.find(b"\0")
        if idx != -1:
            data = buf[:idx].decode("utf-8")
        else:
            data = buf.decode("utf-8")
        return json.loads(data)

    def ping(self) -> bool:
        try:
            res = self.execute("result = {'pong': True}")
            return res.get("status") == "ok" and res.get("result", {}).get("pong") is True
        except Exception:
            return False

    def get_scene_info(self) -> dict[str, Any]:
        code = """
import bpy
res = {
    'version': bpy.app.version_string,
    'filepath': bpy.data.filepath,
    'objects': [
        {
            'name': obj.name,
            'type': obj.type,
            'location': [round(v, 3) for v in obj.location],
            'rotation': [round(v, 3) for v in obj.rotation_euler],
            'scale': [round(v, 3) for v in obj.scale],
            'visible': obj.visible_get()
        }
        for obj in bpy.context.scene.objects
    ],
    'active_object': bpy.context.active_object.name if bpy.context.active_object else None,
    'collections': [c.name for c in bpy.data.collections],
    'materials': [m.name for m in bpy.data.materials],
    'frame_current': bpy.context.scene.frame_current,
    'frame_end': bpy.context.scene.frame_end,
    'fps': bpy.context.scene.render.fps,
    'resolution': [bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y]
}
result = res
"""
        return self.execute(code).get("result", {})

    def screenshot(self, output_path: str | Path = "/tmp/blender_screenshot.png") -> Path:
        out = Path(output_path).resolve()
        code = f"""
import bpy
filepath = {json.dumps(str(out))}
bpy.ops.screen.screenshot(filepath=filepath)
result = {{'path': filepath}}
"""
        res = self.execute(code)
        if res.get("status") != "ok":
            raise RuntimeError(f"Screenshot failed: {res}")
        return out


def main():
    parser = argparse.ArgumentParser(description="Blender Lab Bridge CLI")
    sub = parser.add_subparsers(dest="subcmd")

    sub.add_parser("ping", help="Ping Blender server")
    sub.add_parser("info", help="Get scene info")

    exec_parser = sub.add_parser("exec", help="Execute python code in Blender")
    exec_parser.add_argument("code", help="Python code or path to .py file")

    look_parser = sub.add_parser("look", help="Capture window screenshot")
    look_parser.add_argument("-o", "--output", default="/tmp/blender_screenshot.png", help="Output path")

    args = parser.parse_args()
    bridge = BlenderBridge()

    if args.subcmd == "ping":
        ok = bridge.ping()
        print("ONLINE" if ok else "OFFLINE")
        sys.exit(0 if ok else 1)
    elif args.subcmd == "info":
        res = bridge.get_scene_info()
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.subcmd == "exec":
        code_str = args.code
        if Path(code_str).is_file():
            code_str = Path(code_str).read_text(encoding="utf-8")
        res = bridge.execute(code_str)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.subcmd == "look":
        out = bridge.screenshot(args.output)
        print(f"Saved: {out}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
