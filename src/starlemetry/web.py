import ipaddress
import json
import threading
import time
from collections.abc import Iterable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import urlsplit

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
        def host_ok(self) -> bool:
            # DNS rebinding guard: a hostile page can point its own name at us, but cannot forge Host.
            h = urlsplit("//" + self.headers.get("Host", "")).hostname or ""
            if h in ("localhost", bind):
                return True
            try:
                ipaddress.ip_address(h)
            except ValueError:
                return False
            return h == "127.0.0.1" or bind == "0.0.0.0"

        def do_GET(self):
            if not self.host_ok():
                self.send_error(403)
            elif self.path == "/":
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
                        # no frame within 1 s: a comment line keeps proxies awake and surfaces dead clients
                        self.wfile.write(f"data: {data}\n\n".encode() if data else b": ping\n\n")
                        self.wfile.flush()
                except OSError:
                    pass  # client left (reset, timeout, no route...); only its handler ends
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


def serve(cls, source, bind: str, port: int, replay: bool = False, on_ready=None) -> None:
    srv = make_server(cls, source, bind, port, replay)
    port = srv.server_address[1]
    # 0.0.0.0 is not an address a browser can open: name this PC, and say the LAN works too.
    print(f"http://127.0.0.1:{port}/ (on the LAN: http://<this-pc-ip>:{port}/)" if bind == "0.0.0.0"
          else f"http://{bind}:{port}/", flush=True)
    if on_ready:
        on_ready()  # bound: the listen backlog accepts connections even before serve_forever
    srv.serve_forever()
