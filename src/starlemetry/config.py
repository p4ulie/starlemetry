"""Saved options: a JSON file in the user's config directory, read once at start."""
import json
import os
import sys
import tempfile
from pathlib import Path

# The `web` settings worth keeping. --replay is left out because it is a one-off action.
KEYS = ("bind", "host", "port", "web_port", "exe", "protoset", "passphrase")
# Only these two can be saved: with one LAN address as the bind, 127.0.0.1 would stop answering,
# and the options page (which only this machine may use) could never be opened again.
BINDS = ("0.0.0.0", "127.0.0.1")


def path() -> Path:
    base = os.environ.get("APPDATA" if os.name == "nt" else "XDG_CONFIG_HOME")
    return Path(base or Path.home() / ".config") / "starlemetry" / "config.json"


def _clean(key: str, value):
    """The value in its stored form; ValueError says what is wrong with it."""
    if key not in KEYS:
        raise ValueError(f"{key}: unknown option")
    text = str(value).strip()
    if key in ("port", "web_port"):
        if not (text.isdecimal() and 0 < int(text) < 65536):
            raise ValueError(f"{key}: a number from 1 to 65535")
        return int(text)
    if key == "bind" and text not in BINDS:
        raise ValueError(f"bind: {' or '.join(BINDS)}")
    if key == "host" and any(c.isspace() or c == "/" for c in text):
        raise ValueError("host: a host name or an IP address")
    return text


def load() -> dict:
    """What is saved. A damaged file or value is reported and skipped, so it never stops a start."""
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
        items = data.items()
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, AttributeError) as e:
        print(f"starlemetry: ignoring {path()}: {e}", file=sys.stderr)
        return {}
    out = {}
    for key, value in items:
        try:
            out[key] = _clean(key, value)
        except ValueError as e:
            print(f"starlemetry: ignoring {path()}: {e}", file=sys.stderr)
    return out


def save(form: dict) -> None:
    """Replace the file with the form. Empty means default, except the passphrase (below)."""
    form = dict(form)
    clear = form.pop("clear_passphrase", False)
    out = {k: _clean(k, v) for k, v in form.items() if str(v).strip()}
    for key in ("exe", "protoset"):
        if key in out and not Path(out[key]).is_file():
            raise ValueError(f"{key}: no such file")
    if "exe" in out and "protoset" in out:
        raise ValueError("exe and protoset: fill in only one of them")
    # The page never receives the saved passphrase, so an empty field has to mean "keep it".
    if "passphrase" not in out and not clear and (old := load().get("passphrase")):
        out["passphrase"] = old
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    # mkstemp creates the file readable by its owner only, and the rename never leaves half a file.
    fd, tmp = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    os.replace(tmp, target)
