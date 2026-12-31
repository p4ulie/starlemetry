# Install

```
uv venv && uv pip install -e .    # from source; or: pipx install .   (Python >= 3.11)
```

## Windows: download and run

1. Turn telemetry on first (see [Enable telemetry](telemetry.md)): put the three lines shown there in `C:\Program Files\Roberts Space Industries\StarCitizen\LIVE\user.cfg` (create the file if it does not exist), then restart the game. Notepad saves it as `user.cfg.txt` unless you choose "Save as type: All files".
2. Download `starlemetry.exe` from the latest [release](../../../releases) and put it anywhere.
3. Double-click it. Windows may say "Windows protected your PC" because the file is not code-signed: click **More info**, then **Run anyway**.
4. A black window opens, starlemetry finds Star Citizen on your drives, starts the dashboard and opens it in your browser at `http://127.0.0.1:2943/`. Close the window to stop it.
5. To see it on a phone, open `http://<your-pc-ip>:2943/` on the phone (same Wi-Fi). The first time, Windows asks whether to allow starlemetry through the firewall: allow it on private networks only.

If it says it cannot find the game, it lists every place it looked. Run it from a terminal with `starlemetry.exe web --exe "D:\Games\StarCitizen\LIVE\Bin64\StarCitizen.exe"` instead, or set `SC_EXE` to that path.

## Linux: download and run

1. Turn telemetry on (see [Enable telemetry](telemetry.md)).
2. Download `starlemetry-linux-x86_64` from the latest [release](../../../releases) and make it executable: `chmod +x starlemetry-linux-x86_64`. It needs no Python; it is built on Ubuntu 22.04, so it needs glibc 2.35 or newer.
3. The game runs under Wine and its folder can be anywhere, so name it the first time: `./starlemetry-linux-x86_64 web --exe "<prefix>/drive_c/Program Files/Roberts Space Industries/StarCitizen/LIVE/Bin64/StarCitizen.exe"`
4. Open `http://127.0.0.1:2943/options` and press **Save**. From then on `./starlemetry-linux-x86_64` alone starts the dashboard and opens your browser.
