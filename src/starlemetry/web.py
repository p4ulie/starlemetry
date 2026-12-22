import json
import threading
import time
from collections.abc import Iterable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources

from google.protobuf.json_format import Error as JsonError, MessageToDict
from google.protobuf.message import DecodeError, Message


def frame_json(cls: type[Message], t: int, raw: bytes) -> str:
    ms = t // 1_000_000
    try:
        d = MessageToDict(cls.FromString(raw), preserving_proto_field_name=True,
                          always_print_fields_with_no_presence=True)
    except (DecodeError, JsonError, ValueError) as e:
        return json.dumps({"t": ms, "error": str(e)})
    return json.dumps({"t": ms, "frame": d})


class Hub:
    # ponytail: keeps only the newest frame; a slow client skips frames instead of buffering
    def __init__(self):
        self._cond = threading.Condition()
        self._seq, self._data = 0, ""

    def publish(self, data: str) -> None:
        with self._cond:
            self._seq, self._data = self._seq + 1, data
            self._cond.notify_all()

    def wait(self, after: int, timeout: float | None = None) -> tuple[int, str]:
        """Block until seq > after; on timeout return (after, "") so callers can check for shutdown."""
        with self._cond:
            if not self._cond.wait_for(lambda: self._seq > after, timeout):
                return after, ""
            return self._seq, self._data


def make_server(cls, source: Iterable[tuple[int, bytes]], bind: str, port: int, replay: bool = False) -> ThreadingHTTPServer:
    hub = Hub()

    def pump():
        prev = None
        for t, raw in source:
            if replay and prev is not None:
                time.sleep(min(max((t - prev) / 1e9, 0), 1.0))  # same pacing as dash.run
            prev = t
            hub.publish(frame_json(cls, t, raw))

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                body = (resources.files("starlemetry") / "static/index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                seq = 0
                try:
                    while not self.server.stopping:
                        seq, data = hub.wait(seq, timeout=1)
                        if data:
                            self.wfile.write(f"data: {data}\n\n".encode())
                            self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass  # client left; only its handler ends
            else:
                self.send_error(404)

        def log_message(self, *a):
            pass

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        stopping = False

        def shutdown(self):
            self.stopping = True  # lets /events loops exit
            super().shutdown()

    srv = Server((bind, port), Handler)
    threading.Thread(target=pump, daemon=True).start()
    return srv


def serve(cls, source, bind: str, port: int, replay: bool = False) -> None:
    srv = make_server(cls, source, bind, port, replay)
    print(f"http://{bind}:{srv.server_address[1]}/", flush=True)
    srv.serve_forever()
