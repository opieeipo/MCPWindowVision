#!/usr/bin/env python3
"""MCP Window Vision — a tiny, zero-dependency MCP server (stdio / JSON-RPC).

Gives an AI assistant eyes on a macOS machine plus access to Unity's Console log:

  - capture_screen      : screenshot the main display (downscaled PNG)
  - capture_region      : screenshot a rectangle {x, y, w, h}
  - read_unity_console  : tail Unity's Editor.log (optionally filtered)

Pure standard library + macOS's built-in ``screencapture`` and ``sips``. No third-party
dependencies, so it runs on the system Python (3.9+).

macOS: the process that runs this (your terminal / the MCP client) needs Screen Recording
permission — System Settings > Privacy & Security > Screen Recording.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile

__all__ = ["main"]

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "mcp-window-vision", "version": "0.1.0"}
UNITY_LOG = os.path.expanduser("~/Library/Logs/Unity/Editor.log")
MAX_DIM = 1600  # downscale the longest side; keeps screenshots token-light


def _log(*a):
    print(*a, file=sys.stderr, flush=True)


def _capture(extra):
    """screencapture into a temp file, downscale with sips, return base64 PNG."""
    fd, path = tempfile.mkstemp(suffix=".png", prefix="mwv_")
    os.close(fd)
    try:
        r = subprocess.run(
            ["screencapture", "-x", "-t", "png", *extra, path], capture_output=True
        )
        if r.returncode != 0 or not os.path.exists(path) or os.path.getsize(path) == 0:
            raise RuntimeError(
                "screencapture failed — grant Screen Recording permission to your "
                "terminal / MCP client (System Settings > Privacy & Security > Screen "
                "Recording). " + r.stderr.decode("utf-8", "ignore")
            )
        subprocess.run(["sips", "-Z", str(MAX_DIM), path], capture_output=True)
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode("ascii")
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


TOOLS = [
    {
        "name": "capture_screen",
        "description": (
            "Take a screenshot of the main display (downscaled) and return it as a PNG "
            "image. Use this to SEE the Unity editor, Game view, Inspector, etc."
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
            "case-insensitive substring)."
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
        return {"content": [{"type": "image", "data": _capture([]), "mimeType": "image/png"}]}
    if name == "capture_region":
        x, y, w, h = (int(args[k]) for k in ("x", "y", "w", "h"))
        b64 = _capture(["-R", f"{x},{y},{w},{h}"])
        return {"content": [{"type": "image", "data": b64, "mimeType": "image/png"}]}
    if name == "read_unity_console":
        n = int(args.get("lines", 120))
        filt = (args.get("filter") or "").lower()
        if not os.path.exists(UNITY_LOG):
            return {"content": [{"type": "text", "text": f"Unity log not found at {UNITY_LOG}"}]}
        with open(UNITY_LOG, "r", errors="ignore") as f:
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
        b64 = _capture([])
        print(f"capture OK — {len(b64)} base64 chars")
        return

    _log("mcp-window-vision ready")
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
