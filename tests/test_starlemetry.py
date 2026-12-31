import json
import urllib.error
import urllib.request
import itertools
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import grpc
import pytest
import rich.console
from google.protobuf import descriptor_pb2

from starlemetry import cli, config, dash, log, schema, stream, web


@pytest.fixture(autouse=True)
def _own_config_dir(tmp_path, monkeypatch):
    # No test may read or overwrite the developer's saved options.
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "xdg"))


def start_fake_on(port, frames):
    def handler(request, context):
        yield from frames

    srv = grpc.server(ThreadPoolExecutor(2))
    srv.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(
        "sc.game.telemetry.v1.GameTelemetryService",
        {"TelemetryStream": grpc.unary_stream_rpc_method_handler(
            handler, request_deserializer=None, response_serializer=None)},
    ),))
    port = srv.add_insecure_port(f"127.0.0.1:{port}")
    srv.start()
    return srv, port


def fake_server(frames):
    return start_fake_on(0, frames)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_frames_yields_raw_bytes():
    srv, port = fake_server([b"\x01\x02", b"", b"\xff" * 300])
    got = [b for _, b in itertools.islice(stream.frames(port=port, retry_s=0.05), 3)]
    assert got == [b"\x01\x02", b"", b"\xff" * 300]
    srv.stop(0)


def test_frames_waits_for_server():
    port = free_port()
    servers = []
    threading.Timer(0.3, lambda: servers.append(start_fake_on(port, [b"hi"])[0])).start()
    t, b = next(stream.frames(port=port, retry_s=0.05))
    assert b == b"hi" and t > 0
    servers[0].stop(0)


def test_log_roundtrip(tmp_path):
    p = tmp_path / "x.jsonl"
    data = [(1, b"\x00a"), (2, b"")]
    log.write(p, data)
    assert list(log.read(p)) == data


def test_read_skips_truncated_line(tmp_path):
    p = tmp_path / "x.jsonl"
    log.write(p, [(1, b"ok")])
    with p.open("a") as f:
        f.write('{"t": 2, "b": "AA')
    assert list(log.read(p)) == [(1, b"ok")]


def fake_fdp():
    P = ".sc.game.telemetry.v1."
    fdp = descriptor_pb2.FileDescriptorProto(
        name="sc/game/telemetry/v1/api.proto", package="sc.game.telemetry.v1", syntax="proto3")
    F = descriptor_pb2.FieldDescriptorProto

    def msg(name, field, num, **kw):
        m = fdp.message_type.add(name=name)
        m.field.add(name=field, number=num, label=F.LABEL_OPTIONAL, **kw)

    msg("ActorVitals", "health", 1, type=F.TYPE_FLOAT)
    msg("ActorFrame", "vitals", 1, type=F.TYPE_MESSAGE, type_name=P + "ActorVitals")
    msg("TelemetryStreamResponse", "actor", 6, type=F.TYPE_MESSAGE, type_name=P + "ActorFrame")
    return fdp


def test_extract_finds_planted_descriptor(tmp_path):
    exe = tmp_path / "StarCitizen.exe"
    exe.write_bytes(b"MZ\x00junk" * 50 + fake_fdp().SerializeToString() + b"\xff\xff\xffjunk")
    cls = schema.response_class(schema.extract(exe))
    msg = cls(); msg.actor.vitals.health = 0.5
    assert cls.FromString(msg.SerializeToString()).actor.vitals.health == 0.5


def test_extract_without_service_raises(tmp_path):
    exe = tmp_path / "StarCitizen.exe"; exe.write_bytes(b"MZ" + b"\x00" * 1000)
    with pytest.raises(schema.SchemaError): schema.extract(exe)


def test_protoset_roundtrip(tmp_path):
    exe = tmp_path / "StarCitizen.exe"; exe.write_bytes(b"xx" + fake_fdp().SerializeToString())
    out = tmp_path / "t.protoset"
    cli.main(["schema", str(exe), "-o", str(out)])
    assert schema.response_class(schema.load(out)).DESCRIPTOR.full_name == "sc.game.telemetry.v1.TelemetryStreamResponse"


def test_extract_with_timestamp_dependency(tmp_path):
    # subprocess: this module must not have timestamp_pb2 loaded already
    code = """
import sys, pathlib
from google.protobuf import descriptor_pb2 as d
from starlemetry import schema
f = d.FileDescriptorProto(name="sc/game/telemetry/v1/api.proto", package="sc.game.telemetry.v1", syntax="proto3")
f.dependency.append("google/protobuf/timestamp.proto")
m = f.message_type.add(name="TelemetryStreamResponse")
m.field.add(name="at", number=1, label=1, type=11, type_name=".google.protobuf.Timestamp")
p = pathlib.Path(sys.argv[1]); p.write_bytes(b"xx" + f.SerializeToString())
cls = schema.response_class(schema.extract(p))
x = cls(); x.at.seconds = 7
assert cls.FromString(x.SerializeToString()).at.seconds == 7
"""
    subprocess.run([sys.executable, "-I", "-c", code, str(tmp_path / "e.exe")], check=True)


def _cls(tmp_path):
    exe = tmp_path / "e.exe"; exe.write_bytes(b"x" + fake_fdp().SerializeToString())
    return schema.response_class(schema.extract(exe))


def tree_text(tree):
    c = rich.console.Console(record=True, width=120); c.print(tree); return c.export_text()


def test_render_shows_fields(tmp_path):
    cls = _cls(tmp_path); m = cls(); m.actor.vitals.health = 0.75
    out = tree_text(dash.render(cls, time.time_ns(), m.SerializeToString()))
    assert "actor" in out and "vitals" in out and "health: 0.75" in out


def test_render_ignores_unknown_fields(tmp_path):
    cls = _cls(tmp_path); m = cls(); m.actor.vitals.health = 1.0
    raw = m.SerializeToString() + b"\xf8\x06\x01"   # field 111 varint 1, unknown to schema
    assert "health: 1.0" in tree_text(dash.render(cls, 0, raw))


def test_render_bad_frame_is_error_node(tmp_path):
    assert "decode error" in tree_text(dash.render(_cls(tmp_path), 0, b"\xff\xff\xff"))


def test_dash_replay_cli(tmp_path, capsys):
    exe = tmp_path / "e.exe"; exe.write_bytes(b"x" + fake_fdp().SerializeToString())
    m = _cls(tmp_path)(); m.actor.vitals.health = 0.25
    lg = tmp_path / "l.jsonl"; log.write(lg, [(1, m.SerializeToString())])
    cli.main(["dash", "--exe", str(exe), "--replay", str(lg)])
    assert "health: 0.25" in capsys.readouterr().out


def test_dash_bad_schema_exits_cleanly(tmp_path):
    bad = tmp_path / "bad.protoset"; bad.write_bytes(b"\xff\xff")
    with pytest.raises(SystemExit) as e: cli.main(["dash", "--protoset", str(bad)])
    assert str(e.value).startswith("starlemetry:")


def test_render_invalid_timestamp_is_error_node(tmp_path):
    from google.protobuf import timestamp_pb2
    exe = tmp_path / "e.exe"
    f = descriptor_pb2.FileDescriptorProto(name="sc/game/telemetry/v1/api.proto", package="sc.game.telemetry.v1", syntax="proto3")
    f.dependency.append("google/protobuf/timestamp.proto")
    f.message_type.add(name="TelemetryStreamResponse").field.add(
        name="at", number=1, label=1, type=11, type_name=".google.protobuf.Timestamp")
    exe.write_bytes(b"x" + f.SerializeToString())
    cls = schema.response_class(schema.extract(exe))
    ts = timestamp_pb2.Timestamp(seconds=10**12).SerializeToString()
    raw = b"\x0a" + bytes([len(ts)]) + ts   # field 1 = valid on the wire, invalid as a Timestamp
    assert "decode error" in tree_text(dash.render(cls, 0, raw))


def two_file_fdps(drop_types=False):
    F = descriptor_pb2.FieldDescriptorProto
    t = descriptor_pb2.FileDescriptorProto(name="sc/game/telemetry/v1/types.proto", package="sc.game.telemetry.v1", syntax="proto3")
    t.message_type.add(name="ActorVitals").field.add(name="health", number=1, label=1, type=F.TYPE_FLOAT)
    a = descriptor_pb2.FileDescriptorProto(name="sc/game/telemetry/v1/api.proto", package="sc.game.telemetry.v1", syntax="proto3")
    a.dependency.append(t.name)
    a.message_type.add(name="TelemetryStreamResponse").field.add(
        name="vitals", number=1, label=1, type=F.TYPE_MESSAGE, type_name=".sc.game.telemetry.v1.ActorVitals")
    return [] if drop_types else [t], a


def test_extract_two_files_cross_dependency(tmp_path):
    ts, a = two_file_fdps()
    exe = tmp_path / "e.exe"
    exe.write_bytes(b"MZ" + ts[0].SerializeToString() + b"\xff\xffjunk" * 20 + a.SerializeToString() + b"\xff")
    cls = schema.response_class(schema.extract(exe))
    m = cls(); m.vitals.health = 2.0
    assert cls.FromString(m.SerializeToString()).vitals.health == 2.0


def test_extract_missing_dependency_raises(tmp_path):
    _, a = two_file_fdps(drop_types=True)
    exe = tmp_path / "e.exe"; exe.write_bytes(b"MZ" + a.SerializeToString())
    with pytest.raises(schema.SchemaError, match="types.proto"):
        schema.extract(exe)
    out = tmp_path / "o.protoset"
    with pytest.raises(SystemExit): cli.main(["schema", str(exe), "-o", str(out)])
    assert not out.exists()


def test_response_class_broken_set_raises():
    _, a = two_file_fdps(drop_types=True)
    with pytest.raises(schema.SchemaError):
        schema.response_class(descriptor_pb2.FileDescriptorSet(file=[a]))


def test_render_columns_side_by_side(tmp_path):
    cls = _cls(tmp_path); m = cls(); m.actor.vitals.health = 0.75
    c = rich.console.Console(record=True, width=160)
    c.print(dash.render(cls, 0, m.SerializeToString()))
    assert "actor.vitals" in c.export_text()


def test_record_creates_out_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(stream, "frames", lambda *a, **k: iter([]))
    cli.main(["record", "--out", str(tmp_path / "x" / "y")])
    assert (tmp_path / "x" / "y").is_dir()


def test_frames_sends_saved_passphrase(tmp_path):
    exe = tmp_path / "Bin64/StarCitizen.exe"
    prof = tmp_path / "user/client/0/Profiles/default/attributes.xml"
    prof.parent.mkdir(parents=True)
    prof.write_text('<Attributes><Attr name="GameTelemetryPassphrase" value="a-b-c"/></Attributes>')
    assert stream.saved_passphrase(exe) == "a-b-c"
    assert stream.saved_passphrase(tmp_path / "nope/Bin64/x.exe") is None

    def handler(request, context):
        if ("authorization", "Bearer a-b-c") not in context.invocation_metadata():
            context.abort(grpc.StatusCode.UNAUTHENTICATED, "no")
        yield b"ok"

    srv = grpc.server(ThreadPoolExecutor(2))
    srv.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(
        "sc.game.telemetry.v1.GameTelemetryService",
        {"TelemetryStream": grpc.unary_stream_rpc_method_handler(
            handler, request_deserializer=None, response_serializer=None)},
    ),))
    port = srv.add_insecure_port("127.0.0.1:0")
    srv.start()
    keys = iter([None, "a-b-c"])  # first attempt unauthenticated, retry reads the passphrase
    _, b = next(stream.frames(port=port, retry_s=0.05, passphrase=lambda: next(keys)))
    assert b == b"ok"
    srv.stop(0)


def test_frame_json_decodes(tmp_path):
    cls = _cls(tmp_path); m = cls(); m.actor.vitals.health = 0.5
    d = json.loads(web.frame_json(cls, 2_000_000_000, m.SerializeToString()))
    assert d["t"] == 2000 and d["frame"]["actor"]["vitals"]["health"] == 0.5


def test_frame_json_bad_frame(tmp_path):
    assert "error" in json.loads(web.frame_json(_cls(tmp_path), 0, b"\xff\xff\xff"))


def test_hub_wait_blocks_until_publish():
    h = web.Hub(); threading.Timer(0.1, h.publish, ["x"]).start()
    assert h.wait(0) == (1, "x")


def _web(tmp_path):
    cls = _cls(tmp_path); m = cls(); m.actor.vitals.health = 0.25
    frames = [(1, b"\xff\xff\xff"), (2, m.SerializeToString())]  # bad frame first: stream must survive
    srv = web.make_server(cls, iter(frames), "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def test_web_serves_page_and_events(tmp_path):
    srv, base = _web(tmp_path)
    assert b"<html" in urllib.request.urlopen(base + "/").read().lower()
    with urllib.request.urlopen(base + "/events", timeout=5) as r:
        d = {}
        while "frame" not in d:  # a late client sees only the newest frame, so read until it
            line = r.readline()
            if line.startswith(b"data: "):
                d = json.loads(line[6:])
    assert d["frame"]["actor"]["vitals"]["health"] == 0.25
    srv.shutdown()


def test_web_client_disconnect_keeps_server(tmp_path):
    srv, base = _web(tmp_path)
    urllib.request.urlopen(base + "/events", timeout=5).close()
    with urllib.request.urlopen(base + "/events", timeout=5) as r:
        line = b""
        while not line.startswith(b"data: "):
            line = r.readline()
    assert "t" in json.loads(line[6:])
    srv.shutdown()


def test_web_cli_defaults(tmp_path, monkeypatch):
    exe = tmp_path / "e.exe"; exe.write_bytes(b"x" + fake_fdp().SerializeToString())
    lg = tmp_path / "l.jsonl"; log.write(lg, [])
    got = []
    monkeypatch.setattr(web, "serve", lambda cls, src, bind, port, replay=False, **kw: got.append((bind, port)))
    cli.main(["web", "--exe", str(exe), "--replay", str(lg)])
    assert got == [("0.0.0.0", 2943)]


def test_web_cli_missing_replay_exits(tmp_path):
    exe = tmp_path / "e.exe"; exe.write_bytes(b"x" + fake_fdp().SerializeToString())
    for cmd in ("web", "dash"):
        with pytest.raises(SystemExit, match="no such file"):
            cli.main([cmd, "--exe", str(exe), "--replay", str(tmp_path / "typo.jsonl")])


def test_web_rejects_foreign_host(tmp_path):
    srv, base = _web(tmp_path)
    def status(host):
        req = urllib.request.Request(base + "/", headers={"Host": host})
        try:
            return urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            return e.code
    assert status("evil.example") == 403
    assert status(f"127.0.0.1:{srv.server_address[1]}") == 200
    assert status("localhost") == 200
    srv.shutdown()


def test_web_events_heartbeat_without_frames(tmp_path):
    srv = web.make_server(_cls(tmp_path), iter([]), "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/events", timeout=3) as r:
        assert r.readline() == b": ping\n"
    srv.shutdown()


def test_candidates_order():
    got = [str(p) for p in cli.candidates({"SC_EXE": "X"}, ["C:", "D:"])]
    ptu = r"C:\Program Files\Roberts Space Industries\StarCitizen\PTU\Bin64\StarCitizen.exe"
    live = r"C:\Program Files\Roberts Space Industries\StarCitizen\LIVE\Bin64\StarCitizen.exe"
    assert got[0] == "X"
    assert got.index(live) < got.index(ptu)
    c = [i for i, s in enumerate(got) if s.startswith("C:")]
    d = [i for i, s in enumerate(got) if s.startswith("D:")]
    assert c and d and max(c) < min(d)


def test_find_exe_picks_first_existing(tmp_path):
    a, b = tmp_path / "a.exe", tmp_path / "b.exe"
    b.write_bytes(b"x")
    found, tried = cli.find_exe({"SC_EXE": str(a)}, [])
    assert found is None and tried == [a]  # a missing SC_EXE is reported, not accepted
    exe = cli.find_exe({"SC_EXE": str(b)}, [])[0]
    assert exe == b


def test_noarg_not_found_exits(monkeypatch, capsys):
    monkeypatch.delenv("SC_EXE", raising=False)
    monkeypatch.setattr(cli, "_drives", lambda: [])
    with pytest.raises(SystemExit) as e:
        cli.main([])
    assert e.value.code == 2
    assert "--exe" in capsys.readouterr().err


def test_noarg_schema_error_exits_without_browser(tmp_path, monkeypatch, capsys):
    exe = tmp_path / "StarCitizen.exe"; exe.write_bytes(b"x")
    opened = []
    def boom(p): raise schema.SchemaError("no telemetry schema")
    monkeypatch.setattr(cli, "find_exe", lambda *a, **k: (exe, [exe]))
    monkeypatch.setattr(schema, "load", boom)
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    with pytest.raises(SystemExit) as e:
        cli.main([])
    assert e.value.code not in (0, None)
    assert "no telemetry schema" in capsys.readouterr().err
    assert opened == []


def test_noarg_found_starts_web(tmp_path, monkeypatch):
    exe = tmp_path / "StarCitizen.exe"; exe.write_bytes(b"x")
    cls = _cls(tmp_path)
    served, opened = [], []
    monkeypatch.setattr(cli, "find_exe", lambda *a, **k: (exe, [exe]))
    monkeypatch.setattr(schema, "load", lambda p: None)
    monkeypatch.setattr(schema, "response_class", lambda s: cls)
    def serve(c, src, bind, port, replay=False, on_ready=None, **kw):
        served.append((bind, port)); on_ready()
    monkeypatch.setattr(web, "serve", serve)
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    cli.main([])
    assert served == [("0.0.0.0", 2943)]
    assert opened == ["http://127.0.0.1:2943/"]


def test_noarg_bind_error_exits_without_browser(tmp_path, monkeypatch, capsys):
    exe = tmp_path / "StarCitizen.exe"; exe.write_bytes(b"x")
    cls = _cls(tmp_path)
    opened = []
    def serve(*a, **k): raise OSError("address in use")
    monkeypatch.setattr(cli, "find_exe", lambda *a, **k: (exe, [exe]))
    monkeypatch.setattr(schema, "load", lambda p: None)
    monkeypatch.setattr(schema, "response_class", lambda s: cls)
    monkeypatch.setattr(web, "serve", serve)
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    with pytest.raises(SystemExit) as e:
        cli.main([])
    assert e.value.code not in (0, None)
    assert "address in use" in capsys.readouterr().err
    assert opened == []


# --- saved options ---

def test_config_roundtrip_is_private(tmp_path):
    exe = tmp_path / "sc.exe"; exe.write_bytes(b"x")
    assert config.load() == {}
    config.save({"bind": "127.0.0.1", "web_port": "8796", "host": " 10.0.0.2 ", "port": 3000,
                 "exe": str(exe), "protoset": "", "passphrase": "a-b"})
    assert config.load() == {"bind": "127.0.0.1", "web_port": 8796, "host": "10.0.0.2", "port": 3000,
                             "exe": str(exe), "passphrase": "a-b"}
    assert config.path().is_relative_to(tmp_path)
    if sys.platform != "win32":
        assert config.path().stat().st_mode & 0o777 == 0o600


def test_config_keeps_passphrase_until_cleared():
    config.save({"passphrase": "a-b"})
    config.save({"passphrase": "", "web_port": 8796})
    assert config.load() == {"passphrase": "a-b", "web_port": 8796}
    config.save({"clear_passphrase": True})
    assert config.load() == {}


@pytest.mark.parametrize("bad", [
    {"web_port": "0"}, {"port": "70000"}, {"port": "x"}, {"bind": "192.168.1.5"},
    {"host": "a b"}, {"exe": "/no/such.exe"}, {"nonsense": 1}])
def test_config_save_rejects_bad_values(bad):
    with pytest.raises(ValueError):
        config.save(bad)
    assert not config.path().exists()


def test_config_load_survives_a_broken_file(capsys):
    config.path().parent.mkdir(parents=True)
    config.path().write_text("{not json")
    assert config.load() == {} and "config.json" in capsys.readouterr().err
    config.path().write_text('{"web_port": "nope", "port": 3000, "other": 1}')
    assert config.load() == {"port": 3000}


def test_saved_options_apply_and_command_line_wins(tmp_path, monkeypatch):
    exe = tmp_path / "e.exe"; exe.write_bytes(b"x" + fake_fdp().SerializeToString())
    config.save({"bind": "127.0.0.1", "web_port": 8796, "exe": str(exe), "host": "10.0.0.2",
                 "port": 3000, "passphrase": "saved"})
    got, live = [], []
    monkeypatch.delenv("STARLEMETRY_PASSPHRASE", raising=False)
    monkeypatch.setattr(stream, "frames", lambda host, port, passphrase: live.append((host, port, passphrase())))
    monkeypatch.setattr(web, "serve", lambda cls, src, bind, port, **kw: got.append((bind, port, kw["overridden"])))
    cli.main(["web"])
    cli.main(["web", "--web-port", "9000", "--host", "h", "--passphrase", "cli"])
    assert got == [("127.0.0.1", 8796, []), ("127.0.0.1", 9000, ["host", "web_port", "passphrase"])]
    assert live == [("10.0.0.2", 3000, "saved"), ("h", 3000, "cli")]


def test_noarg_uses_saved_exe_and_port(tmp_path, monkeypatch):
    exe = tmp_path / "e.exe"; exe.write_bytes(b"x" + fake_fdp().SerializeToString())
    config.save({"exe": str(exe), "web_port": 8796})
    served, opened = [], []
    monkeypatch.setattr(cli, "find_exe", lambda *a, **k: (None, []))
    monkeypatch.setattr(web, "serve", lambda c, s, bind, port, on_ready=None, **kw: (served.append(port), on_ready()))
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    cli.main([])
    assert served == [8796] and opened == ["http://127.0.0.1:8796/"]


def _options_server(tmp_path, **kw):
    srv = web.make_server(_cls(tmp_path), iter([]), "127.0.0.1", 0, **kw)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _fetch(url, body=None, **headers):
    if body is not None:
        headers = {"Content-Type": "application/json", **headers}
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers), timeout=5)
    except urllib.error.HTTPError as e:
        r = e
    with r:
        return r.status, r.read().decode()


def test_is_local():
    assert all(map(web.is_local, ["127.0.0.1", "::1", "::ffff:127.0.0.1"]))
    assert not any(map(web.is_local, ["192.168.1.5", "10.0.0.1", "fe80::1", "::ffff:192.168.1.5"]))


def test_options_page_saves_from_this_machine(tmp_path):
    srv, base = _options_server(tmp_path, running={"web_port": 2943, "exe": None}, overridden=["web_port"])
    assert "starlemetry options" in _fetch(base + "/options")[1]
    assert _fetch(base + "/style.css")[0] == 200
    status, text = _fetch(base + "/options.json", {"web_port": "8796", "passphrase": "s3cret"}, Origin=base)
    assert status == 200 and "next start" in text
    assert config.load() == {"web_port": 8796, "passphrase": "s3cret"}
    status, text = _fetch(base + "/options.json")
    d = json.loads(text)
    assert d["values"] == {"web_port": 8796} and d["passphrase_saved"] and d["overridden"] == ["web_port"]
    assert "s3cret" not in text
    status, text = _fetch(base + "/options.json", {"web_port": "no"})
    assert status == 400 and "web_port" in text
    assert _fetch(base + "/options.json", b"[1")[0] == 400
    srv.shutdown()


def test_options_refused_from_another_machine(tmp_path, monkeypatch):
    srv, base = _options_server(tmp_path)
    monkeypatch.setattr(web, "is_local", lambda addr: False)
    for url, body in (("/options", None), ("/options.json", None), ("/options.json", {"web_port": 8796})):
        status, text = _fetch(base + url, body)
        assert status == 403 and "only" in text and "127.0.0.1" in text
    assert not config.path().exists()
    assert _fetch(base + "/")[0] == 200  # the dashboard itself stays open to the LAN
    srv.shutdown()


def test_options_refuses_other_web_pages(tmp_path):
    # A hostile page open in this PC's browser also connects from 127.0.0.1.
    srv, base = _options_server(tmp_path)
    assert _fetch(base + "/options.json", {"web_port": 8796}, Origin="http://evil.example")[0] == 403
    assert _fetch(base + "/options.json", {"web_port": 8796}, **{"Content-Type": "text/plain"})[0] == 403
    assert not config.path().exists()
    srv.shutdown()


# --- scripts/service.sh ---

SERVICE_SH = __import__("pathlib").Path(__file__).resolve().parent.parent / "scripts" / "service.sh"


def run_service(tmp_path, action, **env):
    stub = tmp_path / "stubctl"
    stub.write_text(f'#!/bin/sh\necho "$@" >> "{tmp_path}/calls"\n')
    stub.chmod(0o755)
    fake = tmp_path / "fake-starlemetry"
    fake.write_text(""); fake.chmod(0o755)
    full = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "SYSTEMCTL": str(stub), "STARLEMETRY_BIN": str(fake), **env}
    return subprocess.run(["sh", str(SERVICE_SH), action], env=full, capture_output=True, text=True)


def unit_path(tmp_path):
    return tmp_path / "cfg" / "systemd" / "user" / "starlemetry-web.service"


def test_service_install_writes_unit(tmp_path):
    exe = tmp_path / "Star Citizen" / "StarCitizen.exe"
    exe.parent.mkdir()
    exe.write_text("")
    r = run_service(tmp_path, "install", SC_EXE=str(exe))
    assert r.returncode == 0, r.stderr
    unit = unit_path(tmp_path).read_text()
    assert f'"--exe" "{exe}"' in unit
    assert "--bind" not in unit  # or the bind saved on the options page would never apply
    assert "Restart=on-failure" in unit and "WantedBy=default.target" in unit
    calls = (tmp_path / "calls").read_text().splitlines()
    assert calls == ["--user daemon-reload", "--user enable starlemetry-web", "--user restart starlemetry-web"]


def test_service_install_needs_sc_exe(tmp_path):
    for env in ({}, {"SC_EXE": str(tmp_path / "missing.exe")}):
        r = run_service(tmp_path, "install", **env)
        assert r.returncode == 1 and "SC_EXE" in r.stderr
        assert not unit_path(tmp_path).exists()
        assert not (tmp_path / "calls").exists()


def test_service_install_needs_venv(tmp_path):
    exe = tmp_path / "sc.exe"
    exe.write_text("")
    r = run_service(tmp_path, "install", SC_EXE=str(exe), STARLEMETRY_BIN=str(tmp_path / "nope"))
    assert r.returncode == 1 and "uv venv" in r.stderr
    assert not unit_path(tmp_path).exists()


def test_service_install_absolute_exe_and_dollar(tmp_path):
    d = tmp_path / "a$b"
    d.mkdir()
    (d / "sc.exe").write_text("")
    r = run_service(tmp_path, "install", SC_EXE=str(d / "sc.exe"))
    assert r.returncode == 0, r.stderr
    assert f'"{tmp_path}/a$$b/sc.exe"' in unit_path(tmp_path).read_text()


def test_service_uninstall(tmp_path):
    exe = tmp_path / "sc.exe"
    exe.write_text("")
    run_service(tmp_path, "install", SC_EXE=str(exe))
    (tmp_path / "calls").unlink()
    r = run_service(tmp_path, "uninstall")
    assert r.returncode == 0, r.stderr
    assert not unit_path(tmp_path).exists()
    assert (tmp_path / "calls").read_text().splitlines()[0] == "--user disable --now starlemetry-web"
