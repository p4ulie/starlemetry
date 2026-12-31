# starlemetry

Reads Star Citizen's local gRPC telemetry feed (server-streaming RPC on port 2942) and records it to a JSONL log. It can also extract the schema from `StarCitizen.exe` and show a live text-UI dashboard.

> **Unofficial fan project.** starlemetry is not affiliated with, authorized, or endorsed by Cloud Imperium Games (CIG) or Roberts Space Industries (RSI). Cloud Imperium Games / Roberts Space Industries is the sole owner of all copyright, trademarks and intellectual property in *Star Citizen*, *Squadron 42* and everything related to them. All game names and data belong to their owner.

## Install

```
uv venv && uv pip install -e .    # or: pipx install .   (Python >= 3.11)
```

### Windows: download and run

1. Turn telemetry on first (see "Enable telemetry" below): put the three lines shown there in `C:\Program Files\Roberts Space Industries\StarCitizen\LIVE\user.cfg` (create the file if it does not exist), then restart the game. Notepad saves it as `user.cfg.txt` unless you choose "Save as type: All files".
2. Download `starlemetry.exe` from the latest [release](../../releases) and put it anywhere.
3. Double-click it. Windows may say "Windows protected your PC" because the file is not code-signed: click **More info**, then **Run anyway**.
4. A black window opens, starlemetry finds Star Citizen on your drives, starts the dashboard and opens it in your browser at `http://127.0.0.1:2943/`. Close the window to stop it.
5. To see it on a phone, open `http://<your-pc-ip>:2943/` on the phone (same Wi-Fi). The first time, Windows asks whether to allow starlemetry through the firewall: allow it on private networks only.

If it says it cannot find the game, it lists every place it looked. Run it from a terminal with `starlemetry.exe web --exe "D:\Games\StarCitizen\LIVE\Bin64\StarCitizen.exe"` instead, or set `SC_EXE` to that path.

### Linux: download and run

1. Turn telemetry on (see "Enable telemetry" below).
2. Download `starlemetry-linux-x86_64` from the latest [release](../../releases) and make it executable: `chmod +x starlemetry-linux-x86_64`. It needs no Python; it is built on Ubuntu 22.04, so it needs glibc 2.35 or newer.
3. The game runs under Wine and its folder can be anywhere, so name it the first time: `./starlemetry-linux-x86_64 web --exe "<prefix>/drive_c/Program Files/Roberts Space Industries/StarCitizen/LIVE/Bin64/StarCitizen.exe"`
4. Open `http://127.0.0.1:2943/options` and press **Save**. From then on `./starlemetry-linux-x86_64` alone starts the dashboard and opens your browser.

## Enable telemetry

The feed is off by default, and CIG has toggled it between builds. Put these lines in `StarCitizen/LIVE/user.cfg` (create it next to `Bin64/`; under Wine that is inside the prefix, e.g. `drive_c/Program Files/Roberts Space Industries/StarCitizen/LIVE/user.cfg`):

```
grpc.client.server.enabled = 1
grpc.client.server.port = 2942
server.game.telemetry.enabled = 1
```

Use the dotted form; the dashed `server-game-telemetry-enabled 1` is ignored. The game reads the file only at startup, so restart it. Without the file starlemetry keeps printing `telemetry unavailable ... (UNAVAILABLE)`. `Game.log` should show `Local services server is running on 127.0.0.1:2942` once your character spawns. If you changed `grpc.client.server.port`, pass `--port` (default 2942).

The game requires a passphrase: the game generates one and saves it in `LIVE/user/client/0/Profiles/default/attributes.xml` (also shown in the game's options). starlemetry reads it from there via `--exe` or `$SC_EXE` and re-reads it after every reconnect, so a regenerated passphrase is picked up. Otherwise pass `--passphrase` or set `STARLEMETRY_PASSPHRASE`.

If the game runs on another machine, also set `grpc.client.server.external=1`.

> **Security:** `grpc.client.server.external=1` binds 0.0.0.0 with no authentication. Anyone on the LAN can read your telemetry and trigger allowlisted game actions. Use it only on a trusted network and turn it off when done.

`record` needs no schema. `dash` does: point `--exe` at `StarCitizen/LIVE/Bin64/StarCitizen.exe`, or extract once with `starlemetry schema` and pass `--protoset`. A protoset must match the game build; re-extract after every patch.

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

## Linux: run as a user service

Keep the web second screen running in the background (starts at login):

```sh
SC_EXE=/path/to/StarCitizen/LIVE/Bin64/StarCitizen.exe mise run service:install
mise run service:logs        # follow the log
mise run service:uninstall
```

It binds `0.0.0.0` (unless the options page says otherwise) so your phone can reach it; installing again replaces the unit and restarts the service. For a phone to connect, open TCP 2943 to your LAN only, e.g. `sudo ufw allow from 192.168.1.0/24 to any port 2943 proto tcp`. The service has no authentication and runs from every login: see the Security note under "Second screen". To keep it local-only, install with `STARLEMETRY_BIND=127.0.0.1`.

## Development

```
uv venv && uv pip install -e '.[dev]'
.venv/bin/pytest -q
```

## License

MIT, see [LICENSE](LICENSE).
