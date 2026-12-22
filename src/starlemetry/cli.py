import argparse
import os
import string
import sys
import threading
import time
import webbrowser
from collections.abc import Iterable, Mapping
from pathlib import Path

from google.protobuf.message import Error as ProtoError

from . import dash, log, schema, stream, web


_REL = r"Roberts Space Industries\StarCitizen\{}\Bin64\StarCitizen.exe"


def _drives() -> list[str]:
    return [f"{c}:" for c in string.ascii_uppercase[2:]] if os.name == "nt" else []


def candidates(env: Mapping[str, str], drives: Iterable[str]) -> list[Path]:
    """Where StarCitizen.exe may live: $SC_EXE, then per drive PTU before LIVE (the feed is PTU only)."""
    out = [Path(env["SC_EXE"])] if env.get("SC_EXE") else []
    for d in drives:
        for ch in ("PTU", "LIVE"):
            out += [Path(f"{d}\\Program Files\\{_REL.format(ch)}"), Path(f"{d}\\{_REL.format(ch)}")]
    return out


def find_exe(env: Mapping[str, str] = os.environ, drives: Iterable[str] | None = None):
    tried = candidates(env, _drives() if drives is None else drives)
    return next((p for p in tried if p.is_file()), None), tried


def _double_click(p) -> argparse.Namespace:
    exe, tried = find_exe()
    if exe is None:
        print("starlemetry: StarCitizen.exe not found. Looked in:", *map(str, tried), sep="\n  ", file=sys.stderr)
        if os.name == "nt":
            print('Set SC_EXE to the path of StarCitizen.exe, or run from a terminal:\n  starlemetry.exe web --exe "C:\\...\\StarCitizen.exe"', file=sys.stderr)
        else:
            print("Run it again with:  starlemetry web --exe <path to StarCitizen.exe>", file=sys.stderr)
        if sys.stdin.isatty():
            input("Press Enter to close...")
        sys.exit(2)
    url = "http://127.0.0.1:2943/"
    print(f"Using {exe}\nOpen {url}  (Ctrl+C to stop)")
    args = p.parse_args(["web", "--exe", str(exe)])
    args.open_url = url  # opened by _run once the schema has loaded
    return args


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="starlemetry")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record", help="record raw telemetry frames to a JSONL log")
    r.add_argument("--host", default="127.0.0.1")
    r.add_argument("--port", type=int, default=2942)
    r.add_argument("--out", type=Path, default=Path("."))
    r.add_argument("--exe", type=Path, help="StarCitizen.exe, to read the saved passphrase (default: $SC_EXE)")
    c = sub.add_parser("schema", help="extract the telemetry schema from StarCitizen.exe")
    c.add_argument("exe", type=Path)
    c.add_argument("-o", "--out", type=Path, required=True)
    d = sub.add_parser("dash", help="live text-UI dashboard of decoded telemetry")
    g = d.add_mutually_exclusive_group(required=True)
    g.add_argument("--exe", type=Path)
    g.add_argument("--protoset", type=Path)
    src = d.add_mutually_exclusive_group()
    src.add_argument("--replay", type=Path, help="replay a recorded log instead of going live")
    src.add_argument("--host")
    d.add_argument("--port", type=int)
    w = sub.add_parser("web", help="serve decoded telemetry to browsers (second screen)")
    g = w.add_mutually_exclusive_group(required=True)
    g.add_argument("--exe", type=Path)
    g.add_argument("--protoset", type=Path)
    src = w.add_mutually_exclusive_group()
    src.add_argument("--replay", type=Path, help="replay a recorded log instead of going live")
    src.add_argument("--host")
    w.add_argument("--port", type=int)
    w.add_argument("--bind", default="127.0.0.1", help="address to serve on (0.0.0.0 for the LAN)")
    w.add_argument("--web-port", type=int, default=2943)
    for sp in (r, d, w):
        sp.add_argument("--passphrase", help="telemetry passphrase (default: $STARLEMETRY_PASSPHRASE, else read from the game profile)")
    argv = sys.argv[1:] if argv is None else argv
    args = p.parse_args(argv) if argv else _double_click(p)
    try:
        _run(args, p)
    except KeyboardInterrupt:
        sys.exit(0)
    except SystemExit as e:
        if getattr(args, "open_url", None) and e.code not in (0, None):  # double-click: keep the window open
            if isinstance(e.code, str):
                print(e.code, file=sys.stderr)
            if sys.stdin.isatty():
                input("Press Enter to close...")
            sys.exit(e.code if isinstance(e.code, int) else 1)
        raise


def _run(args, p) -> None:
    if args.cmd == "schema":
        try:
            args.out.write_bytes(schema.extract(args.exe).SerializeToString())
        except (schema.SchemaError, OSError) as e:
            sys.exit(f"starlemetry: {e}")
        return
    if args.cmd in ("dash", "web"):
        if args.replay and args.port is not None:
            p.error("--replay excludes --host/--port")
        if args.replay and not Path(args.replay).is_file():
            sys.exit(f"starlemetry: {args.replay}: no such file")
        try:
            cls = schema.response_class(schema.load(args.exe or args.protoset))
        except (schema.SchemaError, OSError, ProtoError) as e:
            sys.exit(f"starlemetry: {e}")
        if args.replay:
            source = log.read(args.replay)
        else:
            source = stream.frames(args.host or "127.0.0.1", args.port or 2942, passphrase=_passphrase(args))
        if args.cmd == "web":
            if getattr(args, "open_url", None):
                # ponytail: fixed 0.5s delay instead of waiting for the bind
                t = threading.Timer(0.5, lambda: webbrowser.open(args.open_url))
                t.daemon = True
                t.start()
            try:
                web.serve(cls, source, args.bind, args.web_port, replay=bool(args.replay))
            except OSError as e:  # port in use, bad address
                sys.exit(f"starlemetry: {e}")
        else:
            dash.run(cls, source, replay=bool(args.replay))
        return
    path = args.out / time.strftime("starlemetry-%Y%m%d-%H%M%S.jsonl")
    args.out.mkdir(parents=True, exist_ok=True)
    print(path)
    log.write(path, stream.frames(args.host, args.port, passphrase=_passphrase(args)))


def _passphrase(args):
    fixed = args.passphrase or os.environ.get("STARLEMETRY_PASSPHRASE")
    exe = args.exe or (Path(os.environ["SC_EXE"]) if os.environ.get("SC_EXE") else None)
    return lambda: fixed or (stream.saved_passphrase(exe) if exe else None)
