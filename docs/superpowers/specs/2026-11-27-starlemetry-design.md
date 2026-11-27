# starlemetry — design

## Intent

Read the Star Citizen client telemetry feed (5.0 PTU, `sc.game.telemetry.v1.GameTelemetryService`,
gRPC on port 2942) from Python. Step one: record the raw frames to a log file. First app on top of
the module: a text-UI dashboard showing every field. The module grows later (devices, exporters).

## Goals

- `starlemetry` Python module that connects to the feed and yields raw frames.
- Recorder that appends every frame, byte-exact, to a log file.
- Schema loader that reads the protobuf schema out of `StarCitizen.exe`, so decoding tracks the build.
- Text-UI dashboard: all telemetry fields, live from the game or replayed from a log.

## Non-goals (for now)

- `TriggerGameAction` / `ListTriggerableActions` (sending inputs to the game).
- Devices, Prometheus, storage beyond the log file, packaging, Docker/Helm.
- Interpreting units (the community has not pinned them down; show raw values).

## Anti-goals

- A game patch must never break recording. The recorder needs no schema.
- Never lose recorded data: the log is append-only and flushed per frame.

## Constraints

- Feed is PTU-only and off by default (`server-game-telemetry-enabled 1` in `PTU/user.cfg`);
  CIG has toggled it between builds. Development must work without a live game → replay from log.
- No server reflection; the schema lives as embedded `FileDescriptorProto`s in `Bin64/StarCitizen.exe`.
- Game may run on another machine (then `grpc-client-server-external 1`) and the exe may not be
  local → the schema can also be loaded from a saved `.protoset` file.
- No auth on the port; we only read.

## Approaches

- **A. Raw frames + schema from exe (picked).** Recorder stores bytes as received; dashboard
  decodes with descriptors extracted from the installed exe. Patch-proof recording, re-decodable
  logs. Cost: ~60 lines of descriptor extraction (port of crypticsh/sctelemetry `protoset.js`).
- B. Vendored community `.proto` + generated stubs. Simplest, but goes stale every patch.
- C. Decode in the recorder, log JSON. Readable, but a wrong schema loses data forever; not "raw".

Picked A because recording must survive patches and the user asked for raw data.

## Design

Python ≥3.11, deps `grpcio`, `protobuf`, `rich`. mise + pyproject like StarAgent. (my call)

- `starlemetry/stream.py` — `frames(host="127.0.0.1", port=2942)`: opens
  `/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream` with an empty request and an
  identity deserializer, yields `(unix_ns, bytes)`. Reconnects every 2 s when the game is down.
- `starlemetry/log.py` — log format: JSON lines `{"t": <unix_ns>, "b": "<base64 frame>"}`, one
  file per recorder run (`starlemetry-YYYYmmdd-HHMMSS.jsonl`). `write(path, frames)` /
  `read(path)`. JSONL chosen over binary: a truncated last line costs one frame, greppable. (my call)
- `starlemetry/schema.py` — `extract(exe_path) -> FileDescriptorSet` (scan for `sc/game/telemetry`,
  walk the FileDescriptorProto fields), `save/load .protoset`, `message_class(fds)` returning the
  dynamic `TelemetryStreamResponse` class.
- CLI `starlemetry`:
  - `record [--host --port --out DIR]`
  - `schema EXE -o file.protoset`
  - `dash (--exe EXE | --protoset FILE) [--host --port | --replay LOG]` — `rich.Live` tree of
    the decoded frame (`MessageToDict`, unset fields shown as defaults), redrawn per frame. (my call)

## Checks

One `tests/` file: fake in-process gRPC server streams canned bytes → `frames()` + log round-trip
is byte-exact; schema extraction finds a `FileDescriptorProto` planted in a fake exe blob.

## Left to the builder

Exact CLI flag names, tree layout details, reconnect logging.
