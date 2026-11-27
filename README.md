# starlemetry

Reads Star Citizen's local gRPC telemetry feed (server-streaming RPC on port 2942) and records it to a JSONL log. Later commands extract the schema from `StarCitizen.exe` and show a text-UI dashboard.

> **Unofficial fan project.** starlemetry is not affiliated with, authorized, or endorsed by Cloud Imperium Games (CIG) or Roberts Space Industries (RSI). Cloud Imperium Games / Roberts Space Industries is the sole owner of all copyright, trademarks and intellectual property in *Star Citizen*, *Squadron 42* and everything related to them. All game names and data belong to their owner.

## Enable telemetry

Add to `StarCitizen/PTU/user.cfg`:

```
server-game-telemetry-enabled 1
```

If the game runs on another machine, also add `grpc-client-server-external 1`.

## Commands

```
starlemetry record [--host H] [--port P] [--out DIR]   # raw frames -> starlemetry-YYYYmmdd-HHMMSS.jsonl
starlemetry schema EXE -o FILE.protoset                # extract the schema from StarCitizen.exe
starlemetry dash (--exe EXE | --protoset FILE) [--host H --port P | --replay LOG]   # live text-UI tree of every field
```

## Development

```
uv venv && uv pip install -e '.[dev]'
.venv/bin/pytest -q
```
