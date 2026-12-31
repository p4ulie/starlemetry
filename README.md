# starlemetry

Reads Star Citizen's local gRPC telemetry feed (server-streaming RPC on port 2942) and records it to a JSONL log. It can also extract the schema from `StarCitizen.exe` and show a live text-UI dashboard.

> **Unofficial fan project.** starlemetry is not affiliated with, authorized, or endorsed by Cloud Imperium Games (CIG) or Roberts Space Industries (RSI). Cloud Imperium Games / Roberts Space Industries is the sole owner of all copyright, trademarks and intellectual property in *Star Citizen*, *Squadron 42* and everything related to them. All game names and data belong to their owner.

## Install

- **Windows:** download `starlemetry.exe` from the latest [release](../../releases) and double-click it. It is not code-signed: in the SmartScreen prompt click **More info**, then **Run anyway**.
- **Linux:** download `starlemetry-linux-x86_64` from the latest [release](../../releases) (glibc 2.35 or newer), then `chmod +x starlemetry-linux-x86_64`.
- **From source** (Python >= 3.11): `uv venv && uv pip install -e .` or `pipx install .`

## Quick start

1. Put these lines in `StarCitizen/LIVE/user.cfg` and restart the game:

   ```
   grpc.client.server.enabled = 1
   grpc.client.server.port = 2942
   server.game.telemetry.enabled = 1
   ```

2. Start the dashboard: double-click the exe on Windows; on Linux name the game the first time, `./starlemetry-linux-x86_64 web --exe <path to StarCitizen.exe>` (from source: `starlemetry web --exe ...`).
3. Open `http://127.0.0.1:2943/`, or `http://<pc-ip>:2943/` from a phone.

> **Security:** the dashboard listens on all interfaces and has no authentication, so anyone on the LAN can read your telemetry. Use it on a trusted network only, or pass `--bind 127.0.0.1`.

## Documentation

- [Install](docs/install.md): step by step for Windows and Linux
- [Enable telemetry](docs/telemetry.md): `user.cfg`, passphrase, game on another machine, schema
- [Commands and second screen](docs/usage.md): `record`, `schema`, `dash`, `web`, the options page
- [Linux user service](docs/service.md): start the dashboard at login

## Development

```
uv venv && uv pip install -e '.[dev]'
.venv/bin/pytest -q
```

## License

MIT, see [LICENSE](LICENSE).
