# Enable telemetry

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
