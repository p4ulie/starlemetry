# Commands and second screen

## Commands

```
starlemetry record [--host H] [--port P] [--out DIR] [--exe EXE | --passphrase P]   # raw frames -> starlemetry-YYYYmmdd-HHMMSS.jsonl
starlemetry schema EXE -o FILE.protoset                # extract the schema from StarCitizen.exe
starlemetry dash (--exe EXE | --protoset FILE) [--host H --port P | --replay LOG] [--passphrase P]   # live text-UI tree of every field
starlemetry web [--exe EXE | --protoset FILE] [--host H --port P | --replay LOG] [--passphrase P] [--bind ADDR] [--web-port N]   # phone/browser dashboard on port 2943, all interfaces by default
```

Shortcut: `SC_EXE=.../LIVE/Bin64/StarCitizen.exe mise run dash` (extra args pass through, e.g. `mise run dash --replay LOG`).

`dash` lays out sub-trees side by side, so a wide terminal shows everything; a small terminal still clips.

## Second screen

`starlemetry web` serves a glanceable page (Auto, Player, Vehicle, Combat, Game, Raw tabs; Auto shows Vehicle when you sit in one, else Player) and pushes every frame to it live. Open `http://127.0.0.1:2943/` on the same machine. Add `#vehicle`, `#player` etc. to the URL to pin a tab. A phone or tablet on the LAN opens `http://<pc-ip>:2943/` (the port must be open in the PC's firewall). The server only answers requests addressed to `localhost` or an IP (not other hostnames), which blocks DNS-rebinding from web pages.

> **Security:** `web` binds `0.0.0.0` by default (use `--bind 127.0.0.1` for this PC only) and has no authentication, like `grpc.client.server.external=1`: anyone on the LAN can read your telemetry. Use it only on a trusted network and stop it when done.

### Options page

`http://127.0.0.1:2943/options` (also linked at the foot of the dashboard) saves the settings of `web`: serve address (whole LAN or this PC only), web port, `StarCitizen.exe` or protoset path, game host and port, and passphrase. They are written to `~/.config/starlemetry/config.json` (`$XDG_CONFIG_HOME` if set; `%APPDATA%\starlemetry\config.json` on Windows) and apply at the next start, both for `starlemetry web` and for a start with no arguments. An option given on the command line wins over the saved one, and so does `STARLEMETRY_PASSPHRASE` for the passphrase. `record` and `dash` do not read the file.

The page works only from the computer that runs starlemetry: other addresses get a refusal, for reading as well as saving. A saved passphrase is kept in that file as plain text, readable by your user only, and is never sent back to the page. If a saved value stops starlemetry from starting, edit or delete the file (the error message prints its path).
