import argparse
import os
import sys
import time
from pathlib import Path

from google.protobuf.message import Error as ProtoError

from . import dash, log, schema, stream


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
    for sp in (r, d):
        sp.add_argument("--passphrase", help="telemetry passphrase (default: $STARLEMETRY_PASSPHRASE, else read from the game profile)")
    args = p.parse_args(argv)
    try:
        _run(args, p)
    except KeyboardInterrupt:
        sys.exit(0)


def _run(args, p) -> None:
    if args.cmd == "schema":
        try:
            args.out.write_bytes(schema.extract(args.exe).SerializeToString())
        except (schema.SchemaError, OSError) as e:
            sys.exit(f"starlemetry: {e}")
        return
    if args.cmd == "dash":
        if args.replay and args.port is not None:
            p.error("--replay excludes --host/--port")
        try:
            cls = schema.response_class(schema.load(args.exe or args.protoset))
        except (schema.SchemaError, OSError, ProtoError) as e:
            sys.exit(f"starlemetry: {e}")
        if args.replay:
            dash.run(cls, log.read(args.replay), replay=True)
        else:
            dash.run(cls, stream.frames(args.host or "127.0.0.1", args.port or 2942, passphrase=_passphrase(args)))
        return
    path = args.out / time.strftime("starlemetry-%Y%m%d-%H%M%S.jsonl")
    args.out.mkdir(parents=True, exist_ok=True)
    print(path)
    log.write(path, stream.frames(args.host, args.port, passphrase=_passphrase(args)))


def _passphrase(args):
    fixed = args.passphrase or os.environ.get("STARLEMETRY_PASSPHRASE")
    exe = args.exe or (Path(os.environ["SC_EXE"]) if os.environ.get("SC_EXE") else None)
    return lambda: fixed or (stream.saved_passphrase(exe) if exe else None)
