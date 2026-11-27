# starlemetry Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Python module + CLI that records Star Citizen's gRPC telemetry frames raw to a log, extracts the schema from `StarCitizen.exe`, and shows every field in a text-UI dashboard (live or replayed).

**Architecture:** `stream.py` yields raw frame bytes from the gRPC server-stream (identity deserializer, no schema). `log.py` reads/writes JSONL (`{"t": unix_ns, "b": base64}`). `schema.py` scans the exe for embedded `FileDescriptorProto`s and builds a dynamic `TelemetryStreamResponse` class. `dash.py` decodes frames and renders a `rich` tree. `cli.py` wires subcommands.

**Tech Stack:** Python ≥3.11, `grpcio`, `protobuf`, `rich`, `pytest`; venv via `uv`.

**Spec:** `docs/superpowers/specs/2026-11-27-starlemetry-design.md`

## Global Constraints

- Repo root: `/home/paulie/Work/Personal/star-citizen/starlemetry` (git already initialised by the controller; branch `main`; no remote).
- Layout `src/starlemetry/`, tests in `tests/test_starlemetry.py` (one file, all tests).
- RPC path exactly `/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream`; request is the empty message → serialize as `b""`.
- Defaults: host `127.0.0.1`, port `2942`, reconnect delay 2 s.
- Log line format exactly `{"t": <int unix_ns>, "b": "<base64 of frame bytes>"}\n`; file name `starlemetry-YYYYmmdd-HHMMSS.jsonl`; flush after every line.
- Recorder must not import or need the schema.
- Response message full name `sc.game.telemetry.v1.TelemetryStreamResponse`; schema needle `b"sc/game/telemetry"`.
- Out of scope: TriggerGameAction/ListTriggerableActions, devices, Prometheus, Docker/Helm, unit interpretation.
- Run tests with `.venv/bin/pytest -q`.

## Review Focus

1. Game not running / port closed → `frames()` keeps retrying, never raises; starts yielding once the game appears. (Task 1 test `test_frames_waits_for_server`)
2. Recorder killed mid-write → last line truncated; `read()` skips the bad line and returns the rest. (Task 1 test `test_read_skips_truncated_line`)
3. Exe without the telemetry service (old/other build, wrong file) → `SchemaError` with a clear message, not a protobuf traceback. (Task 2 test `test_extract_without_service_raises`)
4. Frame carries fields newer than the schema → decoding still works, known fields shown. (Task 3 test `test_render_ignores_unknown_fields`)
5. Ctrl+C in `record` / `dash` → clean exit (no traceback), log intact. (Task 1/3: catch `KeyboardInterrupt` in `cli.main`; covered by per-line flush, no test)

---

### Task 1: Project setup, raw stream, log, `record` command

**Files:**
- Create: `pyproject.toml`, `mise.toml`, `.gitignore`, `README.md`, `src/starlemetry/__init__.py`, `src/starlemetry/stream.py`, `src/starlemetry/log.py`, `src/starlemetry/cli.py`
- Test: `tests/test_starlemetry.py`

**Interfaces:**
- Produces:
  - `stream.METHOD: str` = the RPC path above
  - `stream.frames(host: str = "127.0.0.1", port: int = 2942, retry_s: float = 2.0) -> Iterator[tuple[int, bytes]]` — infinite; `(time.time_ns(), raw_bytes)`
  - `log.write(path: Path, frames: Iterable[tuple[int, bytes]]) -> None` — appends, flushes per line
  - `log.read(path: Path) -> Iterator[tuple[int, bytes]]` — skips undecodable lines
  - `cli.main(argv: list[str] | None = None) -> None`; console script `starlemetry = "starlemetry.cli:main"`
  - `starlemetry record [--host H] [--port P] [--out DIR]` (DIR default `.`), prints the log path it writes

- [ ] **Step 1: Setup.** `pyproject.toml` (setuptools, `src` layout, name `starlemetry`, version `0.1.0`, deps `grpcio`, `protobuf`, `rich`; extra `dev = ["pytest>=8"]`; author `Pavol Antalik`). `.gitignore` for `.venv/`, `__pycache__/`, `*.jsonl`, `*.protoset`. `mise.toml` task `test = ".venv/bin/pytest -q"`. README: what it is, the `user.cfg` line (`server-game-telemetry-enabled 1`, file at `StarCitizen/PTU/user.cfg`; `grpc-client-server-external 1` when the game is on another machine), the three commands, and the unofficial-fan-project/CIG-copyright note copied in spirit from `../StarAgent/README.md`. Run `uv venv && uv pip install -e '.[dev]'`.

- [ ] **Step 2: Write failing tests.** Helper `fake_server(frames: list[bytes]) -> (grpc.Server, port)`: `grpc.server(ThreadPoolExecutor(2))`, `grpc.method_handlers_generic_handler("sc.game.telemetry.v1.GameTelemetryService", {"TelemetryStream": grpc.unary_stream_rpc_method_handler(handler, request_deserializer=None, response_serializer=None)})` where handler yields the given bytes; `add_insecure_port("127.0.0.1:0")`.

```python
def test_frames_yields_raw_bytes():
    srv, port = fake_server([b"\x01\x02", b"", b"\xff" * 300])
    got = [b for _, b in itertools.islice(stream.frames(port=port, retry_s=0.05), 3)]
    assert got == [b"\x01\x02", b"", b"\xff" * 300]

def test_frames_waits_for_server():
    port = free_port()  # bind socket to 127.0.0.1:0, read port, close
    threading.Timer(0.3, lambda: start_fake_on(port, [b"hi"])).start()
    t, b = next(stream.frames(port=port, retry_s=0.05))
    assert b == b"hi" and t > 0

def test_log_roundtrip(tmp_path):
    p = tmp_path / "x.jsonl"
    data = [(1, b"\x00a"), (2, b"")]
    log.write(p, data)
    assert list(log.read(p)) == data

def test_read_skips_truncated_line(tmp_path):
    p = tmp_path / "x.jsonl"
    log.write(p, [(1, b"ok")])
    with p.open("a") as f: f.write('{"t": 2, "b": "AA')
    assert list(log.read(p)) == [(1, b"ok")]
```

Note: an empty frame (`b""`) must survive — gRPC may deliver it; base64 of `b""` is `""`.

- [ ] **Step 3: Run tests, verify they fail.** `.venv/bin/pytest -q` → FAIL (ImportError).
- [ ] **Step 4: Implement.** `frames`: `grpc.insecure_channel(f"{host}:{port}")`, `channel.unary_stream(METHOD, request_serializer=None, response_deserializer=None)`, call with `b""`, wrap `grpc.RpcError` (and stream end) → close channel, `time.sleep(retry_s)`, reconnect; print one line to stderr on disconnect (not per retry). `record` builds `out / time.strftime("starlemetry-%Y%m%d-%H%M%S.jsonl")`.
- [ ] **Step 5: Run tests, verify they pass.** `.venv/bin/pytest -q` → 4 passed.
- [ ] **Step 6: Commit.** `git add -A && git commit -m "Record raw telemetry frames to a JSONL log"`

### Task 2: Schema extraction from StarCitizen.exe, `schema` command

**Files:**
- Create: `src/starlemetry/schema.py`
- Modify: `src/starlemetry/cli.py` (add `schema` subcommand)
- Test: `tests/test_starlemetry.py`

**Interfaces:**
- Produces:
  - `schema.SchemaError(Exception)`
  - `schema.extract(exe: Path) -> descriptor_pb2.FileDescriptorSet` — raises `SchemaError` if no file defines `sc.game.telemetry.v1.TelemetryStreamResponse`
  - `schema.load(path: Path) -> FileDescriptorSet` — `.protoset` file if suffix is `.protoset`, else treat as exe and `extract`
  - `schema.response_class(fds: FileDescriptorSet) -> type[Message]`
  - `starlemetry schema EXE -o OUT.protoset` (writes `fds.SerializeToString()`)

- [ ] **Step 1: Write failing tests.** Helper `fake_fdp() -> FileDescriptorProto`: name `sc/game/telemetry/v1/api.proto`, package `sc.game.telemetry.v1`, syntax `proto3`, messages `ActorVitals {float health = 1;}`, `ActorFrame {ActorVitals vitals = 1;}`, `TelemetryStreamResponse {ActorFrame actor = 6;}` (type_name `.sc.game.telemetry.v1.ActorFrame` etc.).

```python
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
```

- [ ] **Step 2: Run tests, verify they fail.**
- [ ] **Step 3: Implement `extract`.** Port of crypticsh/sctelemetry `server/telemetry/protoset.js` (`extractFromBuffer` + `walk`). Algorithm:
  - Read exe bytes (`Path.read_bytes()`; ~190 MB is fine — `ponytail:` comment, mmap if memory matters).
  - For each occurrence `n` of `b"sc/game/telemetry"`: for `back in (2, 3)`: `s = n - back`; require `data[s] == 0x0a`, the varint at `s+1` ends exactly at `n`, and `data[n:n+len]` ends with `b".proto"`.
  - Walk fields from `s` while each tag's `(field, wiretype)` is in `{1:2,2:2,3:2,4:2,5:2,6:2,7:2,8:2,9:2,10:0,11:0,12:2,14:0}` and field 1 does not appear twice; stop on bad varint or overrun. Slice `data[s:end]`.
  - `FileDescriptorProto.FromString(slice)`; skip on `DecodeError`; keep the longest slice per `name`.
  - Order dependencies first (simple repeated pass); for deps starting with `google/protobuf/` that weren't found, prepend `descriptor_pool.Default().FindFileByName(dep)` copied via `CopyToProto` (import `google.protobuf.descriptor_pb2` etc. so they exist).
  - Raise `SchemaError("no sc.game.telemetry schema in <exe> — wrong file or a build without telemetry")` if the response message isn't defined.
- [ ] **Step 4: Implement `response_class`.** Fresh `descriptor_pool.DescriptorPool()`, `pool.Add(fdp)` for each, `message_factory.GetMessageClass(pool.FindMessageTypeByName(...))`.
- [ ] **Step 5: Run tests, verify they pass.** → 7 passed.
- [ ] **Step 6: Commit.** `git commit -am "Extract the telemetry schema from StarCitizen.exe"` (plus `git add` new files)

### Task 3: Text-UI dashboard, `dash` command

**Files:**
- Create: `src/starlemetry/dash.py`
- Modify: `src/starlemetry/cli.py` (add `dash`), `README.md` (usage line)
- Test: `tests/test_starlemetry.py`

**Interfaces:**
- Consumes: `stream.frames`, `log.read`, `schema.load`, `schema.response_class`
- Produces:
  - `dash.render(cls: type[Message], t: int, raw: bytes) -> rich.tree.Tree` — root label shows frame time (local `HH:MM:SS.mmm`); one branch per message field, leaves `name: value`; uses `MessageToDict(msg, preserving_proto_field_name=True, always_print_fields_with_no_presence=True)` (protobuf ≥5.26 name; fall back to `including_default_value_fields` only if the installed version lacks it).
  - `dash.run(cls, source: Iterable[tuple[int, bytes]], replay: bool = False) -> None` — `rich.live.Live(refresh_per_second=20)`, update per frame; when `replay`, sleep the original gap between frame timestamps (cap 1 s).
  - `starlemetry dash (--exe EXE | --protoset FILE) [--host H --port P | --replay LOG]`

- [ ] **Step 1: Write failing tests.**

```python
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
```

- [ ] **Step 2: Run tests, verify they fail.**
- [ ] **Step 3: Implement `render`, `run`, `dash` subcommand.** `cli.main` catches `KeyboardInterrupt` for all subcommands and exits 0.
- [ ] **Step 4: Run tests, verify they pass.** → 9 passed.
- [ ] **Step 5: Smoke test by hand.** Write a log with `log.write` from a few `fake_fdp` frames, run `.venv/bin/starlemetry dash --exe <fake exe> --replay <log>`; tree appears, exits at end of log.
- [ ] **Step 6: Commit.** `git add -A && git commit -m "Text-UI dashboard for live or replayed telemetry"`
