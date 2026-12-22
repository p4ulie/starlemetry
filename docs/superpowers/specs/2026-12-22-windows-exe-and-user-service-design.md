# Windows exe and Linux user service

## Intent

Make `starlemetry web` easy to run where people play: a double-click `starlemetry.exe` for Windows players
(the repo is public, so other players are assumed), and an always-on systemd user service for the owner's Linux
machine (Star Citizen under Wine), installed through mise. Linux stays a Python install (`pipx` / venv) — no
Linux binary, no AppImage. No macOS build (the game does not run there).

## Goals

1. **Double-click mode.** `starlemetry` with no arguments: find `StarCitizen.exe`, start `web` on the defaults,
   open the browser at the page. Search order: `$SC_EXE`; then on every drive letter `C:`–`Z:` the folders
   `Program Files\Roberts Space Industries\StarCitizen\{PTU,LIVE}\Bin64\StarCitizen.exe` and
   `Roberts Space Industries\StarCitizen\{PTU,LIVE}\Bin64\StarCitizen.exe` (PTU first: the feed is PTU only).
   Not found → print every path tried and how to pass `--exe`, then wait for Enter so a double-clicked console
   window does not vanish. Any other subcommand behaves as today.
2. **Windows exe.** PyInstaller one-file `starlemetry.exe` bundling `static/index.html` (console app).
3. **Release workflow** `.github/workflows/windows.yml` on `windows-latest`: triggers on tags `v*` and on
   `workflow_dispatch`. Builds, smoke-tests (`starlemetry.exe --help`, and `web --replay` serving `/` with a
   tiny generated log), uploads the exe as an artifact always, and attaches it to the GitHub Release on tags.
4. **User service** via mise tasks:
   - `service:install` writes `~/.config/systemd/user/starlemetry-web.service` (ExecStart = this checkout's
     `.venv/bin/starlemetry web --exe "$SC_EXE" --bind "$STARLEMETRY_BIND"` with `STARLEMETRY_BIND` default
     `0.0.0.0`; `SC_EXE` captured at install time, required), `Restart=on-failure`, `WantedBy=default.target`,
     then `daemon-reload` and `enable --now`.
   - `service:uninstall` disables, stops, removes the unit, reloads.
   - `service:logs` follows `journalctl --user -u starlemetry-web`.
5. README: "Windows: download and run" (SmartScreen "More info → Run anyway", the PTU `user.cfg` line, the
   firewall prompt when using a phone) and "Linux: run as a user service". CHANGELOG; version 0.3.0.

## Non-goals

Code signing, auto-update, macOS, Linux binaries, a Windows service, tray icon.

## Constraints

- No new runtime dependency (PyInstaller is a build-time tool in CI only).
- Never tag or create a release without the owner asking; the workflow_dispatch artifact is the test path.
- Opening the browser uses stdlib `webbrowser`.

## Approaches considered

- PyInstaller one-file in GitHub Actions — chosen: standard, works with grpcio wheels, free on a public repo.
- Nuitka — smaller and faster but slow CI builds and more toolchain; not worth it here.
- AppImage / Linux binary — rejected by the owner: Python is plenty for a terminal app.
