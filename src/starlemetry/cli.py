import argparse
import sys
import time
from pathlib import Path

from . import log, stream


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="starlemetry")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record", help="record raw telemetry frames to a JSONL log")
    r.add_argument("--host", default="127.0.0.1")
    r.add_argument("--port", type=int, default=2942)
    r.add_argument("--out", type=Path, default=Path("."))
    args = p.parse_args(argv)
    try:
        path = args.out / time.strftime("starlemetry-%Y%m%d-%H%M%S.jsonl")
        print(path)
        log.write(path, stream.frames(args.host, args.port))
    except KeyboardInterrupt:
        sys.exit(0)
