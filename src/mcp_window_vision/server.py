#!/usr/bin/env python3
"""MCP Window Vision — cross-platform MCP stdio server (JSON-RPC).

Gives an AI assistant eyes on the screen plus Unity's Console log, on
macOS / Windows / Linux:

  - capture_screen      : screenshot the primary monitor (downscaled PNG)
  - capture_region      : screenshot a rectangle {x, y, w, h}
  - read_unity_console  : tail Unity's Editor.log (path resolved per-OS)

Screenshots use ``mss`` + ``Pillow`` (both cross-platform). Capturing the screen
requires the OS's screen-recording permission where applicable (macOS; Linux needs
X11). The MCP transport itself is pure standard library.
"""
from __future__ import annotations

import base64
import io
import json
import os
import platform
import sys

__all__ = ["main"]

PROTOCOL_VERSION = "2024-11-05"
VERSION = "0.2.0"
SERVER_INFO = {"name": "mcp-window-vision", "version": VERSION}
MAX_DIM = 1600  # downscale the longest side; keeps screenshots token-light


def _log(*a):
    print(*a, file=sys.stderr, flush=True)


def _unity_log_path():
    """Default Unity Editor.log location for the current OS."""
    sysname = platform.system()
    if sysname == "Darwin":
        return os.path.expanduser("~/Library/Logs/Unity/Editor.log")
    if sysname == "Windows":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
        return os.path.join(base, "Unity", "Editor", "Editor.log")
    # Linux / other
    return os.path.expanduser("~/.config/unity3d/Editor.log")


def _capture(region=None):
    """Grab the primary monitor (or a region dict) and return a base64 PNG."""
    try:
        import mss
        from PIL import Image
    except ImportError as e:  # pragma: no cover
        raise RuntimeError(f"screenshot dependencies missing ({e}); run: pip install mss Pillow")

    with mss.mss() as sct:
        monitor = sct.monitors[1] if region is None else region  # monitors[1] = primary
        shot = sct.grab(monitor)

    img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    img.thumbnail((MAX_DIM, MAX_DIM))  # cap longest side, preserve aspect
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


TOOLS = [
    {
        "name": "capture_screen",
        "description": (
            "Take a screenshot of the primary monitor (downscaled) and return it as a "
            "PNG image. Use this to SEE the Unity editor, Game view, Inspector, etc."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "capture_region",
        "description": "Screenshot a rectangular region of the screen (pixels).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number"},
                "y": {"type": "number"},
                "w": {"type": "number"},
                "h": {"type": "number"},
            },
            "required": ["x", "y", "w", "h"],
            "additionalProperties": False,
        },
    },
    {
        "name": "read_unity_console",
        "description": (
            "Read the tail of Unity's Editor.log (Console output: Debug.Log, errors, "
            "compile messages). Args: lines (default 120), filter (optional, "
            "case-insensitive substring). Log path is resolved per-OS."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "lines": {"type": "number"},
                "filter": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
]


def _call(name, args):
    if name == "capture_screen":
        return {"content": [{"type": "image", "data": _capture(), "mimeType": "image/png"}]}
    if name == "capture_region":
        region = {
            "left": int(args["x"]), "top": int(args["y"]),
            "width": int(args["w"]), "height": int(args["h"]),
        }
        return {"content": [{"type": "image", "data": _capture(region), "mimeType": "image/png"}]}
    if name == "read_unity_console":
        path = _unity_log_path()
        n = int(args.get("lines", 120))
        filt = (args.get("filter") or "").lower()
        if not os.path.exists(path):
            return {"content": [{"type": "text", "text": f"Unity log not found at {path}"}]}
        with open(path, "r", errors="ignore") as f:
            lines = f.readlines()[-n:]
        if filt:
            lines = [ln for ln in lines if filt in ln.lower()]
        return {"content": [{"type": "text", "text": "".join(lines) or "(no matching lines)"}]}
    raise ValueError(f"unknown tool: {name}")


def _send(msg):
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def main():
    """Run the stdio MCP server (or a quick capture self-test with --selftest)."""
    if "--selftest" in sys.argv:
        b64 = _capture()
        print(f"capture OK — {len(b64)} base64 chars on {platform.system()}")
        return

    _log(f"mcp-window-vision {VERSION} ready on {platform.system()}")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue

        method, rid = req.get("method"), req.get("id")
        if method == "initialize":
            pv = (req.get("params") or {}).get("protocolVersion", PROTOCOL_VERSION)
            _send({"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": pv,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            }})
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            p = req.get("params") or {}
            try:
                _send({"jsonrpc": "2.0", "id": rid, "result": _call(p.get("name"), p.get("arguments") or {})})
            except Exception as e:  # surface tool errors as content, not a transport crash
                _send({"jsonrpc": "2.0", "id": rid, "result": {
                    "content": [{"type": "text", "text": f"ERROR: {e}"}],
                    "isError": True,
                }})
        elif method == "ping":
            _send({"jsonrpc": "2.0", "id": rid, "result": {}})
        elif method and method.startswith("notifications/"):
            pass  # notifications get no response
        elif rid is not None:
            _send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}})


if __name__ == "__main__":
    main()
