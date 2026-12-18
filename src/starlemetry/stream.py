import sys
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator
from pathlib import Path

import grpc

METHOD = "/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream"


def saved_passphrase(exe: Path) -> str | None:
    """The passphrase the game generated, from the profile next to .../Bin64/StarCitizen.exe."""
    xml = exe.parent.parent / "user/client/0/Profiles/default/attributes.xml"
    try:
        attr = ET.parse(xml).find(".//Attr[@name='GameTelemetryPassphrase']")
    except (OSError, ET.ParseError):  # missing, or mid-write by the game
        return None
    return attr.get("value") if attr is not None else None


def frames(host: str = "127.0.0.1", port: int = 2942, retry_s: float = 2.0,
           passphrase: Callable[[], str | None] = lambda: None) -> Iterator[tuple[int, bytes]]:
    """Infinite stream of (unix_ns, raw_bytes); reconnects forever, re-reading the passphrase each time."""
    down, code = False, ""
    while True:
        channel = grpc.insecure_channel(f"{host}:{port}")
        try:
            call = channel.unary_stream(METHOD, request_serializer=None, response_deserializer=None)
            secret = passphrase()
            meta = [("authorization", f"Bearer {secret}")] if secret else None
            for raw in call(b"", metadata=meta):
                down = False
                yield time.time_ns(), raw
        except grpc.RpcError as e:
            code = e.code().name
        finally:
            channel.close()
        if not down:
            hint = " (wrong or missing passphrase: pass --exe or --passphrase)" if code == "UNAUTHENTICATED" else ""
            print(f"starlemetry: telemetry unavailable at {host}:{port} ({code}){hint}, retrying every {retry_s:g}s", file=sys.stderr)
            down = True
        time.sleep(retry_s)
