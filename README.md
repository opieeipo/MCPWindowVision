# MCP Window Vision

A small, **cross-platform** [MCP](https://modelcontextprotocol.io) server (macOS / Windows /
Linux) that gives an AI assistant **eyes on your screen** and access to **Unity's Console
log** — so an agent working on a GUI app (like a Unity project) can *see* the result and
*read* the errors itself, instead of asking you to screenshot and paste.

Screenshots use [`mss`](https://pypi.org/project/mss/) + [`Pillow`](https://pypi.org/project/Pillow/)
(both cross-platform). The MCP transport is pure standard library. Runs on Python 3.9+.

## Tools

| Tool | What it does |
|------|--------------|
| `capture_screen` | Screenshot the main display (downscaled), returned as a PNG image |
| `capture_region` | Screenshot a rectangle `{x, y, w, h}` (pixels) |
| `read_unity_console` | Tail Unity's `Editor.log` (Debug.Log / errors / compile messages); optional substring filter |

## Requirements

- macOS, Windows, or Linux (Linux capture needs X11)
- Python 3.9+
- macOS only: **Screen Recording permission** for whatever process launches the server
  (your terminal / MCP client): *System Settings → Privacy & Security → Screen Recording*.

Unity `Editor.log` is found automatically per-OS:

| OS | Path |
|----|------|
| macOS | `~/Library/Logs/Unity/Editor.log` |
| Windows | `%LOCALAPPDATA%\Unity\Editor\Editor.log` |
| Linux | `~/.config/unity3d/Editor.log` |

## Install

**Recommended — [`pipx`](https://pipx.pypa.io)** (cross-platform; isolates the tool in its
own environment and puts it on your PATH, sidestepping PEP 668
"externally-managed-environment" errors from system/Homebrew Python):

```bash
pipx install mcp-window-vision
```

Don't have pipx yet? Install it first, then re-run the above:

```bash
brew install pipx      # macOS / Linux
scoop install pipx     # Windows
pipx ensurepath
```

<details>
<summary>Alternative: a plain virtual environment (no pipx)</summary>

```bash
python3 -m venv ~/.venvs/mcp-window-vision
~/.venvs/mcp-window-vision/bin/pip install mcp-window-vision
```

Then use the absolute path `~/.venvs/mcp-window-vision/bin/mcp-window-vision` when
registering below.
</details>

Verify capture works (and the OS permission is granted):

```bash
mcp-window-vision --selftest
# -> "capture OK — NNNNN base64 chars on <OS>"
```

## Use with Claude Code

User scope (available in every project):

```bash
claude mcp add window-vision --scope user -- mcp-window-vision
```

…or per-project via a `.mcp.json` at the project root:

```json
{
  "mcpServers": {
    "window-vision": {
      "type": "stdio",
      "command": "mcp-window-vision"
    }
  }
}
```

If `mcp-window-vision` isn't on your PATH (e.g. the plain-venv install above), use its
absolute path as the `command`. Restart the session so the client picks up the server.

## Develop

```bash
git clone https://github.com/opieeipo/MCPWindowVision
cd MCPWindowVision
pip install -e .
mcp-window-vision --selftest
```

## Roadmap

- v0.1: macOS screen/region capture + Unity log reading.
- v0.2 (current): cross-platform (macOS / Windows / Linux) via `mss` + `Pillow`.
- next: a Unity-side C# bridge for live editor control (run menu items, inspect serialized
  references, enter/exit Play) — closing the loop fully.

## License

MIT
