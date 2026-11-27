import sys
import time
from collections.abc import Iterator

import grpc

METHOD = "/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream"


def frames(host: str = "127.0.0.1", port: int = 2942, retry_s: float = 2.0) -> Iterator[tuple[int, bytes]]:
    """Infinite stream of (unix_ns, raw_bytes); reconnects forever."""
    down = False
    while True:
        channel = grpc.insecure_channel(f"{host}:{port}")
        try:
            call = channel.unary_stream(METHOD, request_serializer=None, response_deserializer=None)
            for raw in call(b""):
                down = False
                yield time.time_ns(), raw
        except grpc.RpcError:
            pass
        finally:
            channel.close()
        if not down:
            print(f"starlemetry: disconnected from {host}:{port}, retrying", file=sys.stderr)
            down = True
        time.sleep(retry_s)
