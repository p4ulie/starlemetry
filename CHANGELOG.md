# Changelog

## Unreleased

- The README is short now; install, telemetry, command and service details moved to `docs/`.
- A one-file Linux program, `starlemetry-linux-x86_64`, built by GitHub Actions and attached to tagged releases next to the Windows exe.
- An options page at `/options` saves the `web` settings (serve address and port, game path, host, port, passphrase) for the next start. It answers only the computer starlemetry runs on.
- `web` no longer needs `--exe` or `--protoset` when one is saved.
- The user service passes `--bind` only when `STARLEMETRY_BIND` is set, so the saved address applies; reinstall the service to pick this up.
- Licensed under MIT (`LICENSE`, `pyproject.toml`).

## 0.3.2 — 2026-12-22

- The feed runs on 5.0 LIVE: the double-click start looks for LIVE before PTU, and the README and service hint point at `LIVE` paths.

## 0.3.1 — 2026-12-22

- `web` (and the double-click start) binds `0.0.0.0` by default, so a phone on the LAN can connect without `--bind`; `--bind 127.0.0.1` keeps it on this PC. The startup line shows a URL a browser can open.

## 0.3.0 — 2026-12-22

- Run `starlemetry` with no arguments: it finds `StarCitizen.exe` (`$SC_EXE`, then the usual install folders on every drive, PTU before LIVE), starts the web dashboard and opens your browser. Not found: it lists the paths it tried and exits with code 2.
- A one-file Windows `starlemetry.exe`, built by GitHub Actions and attached to tagged releases.
- `mise run service:install`, `service:uninstall` and `service:logs` run the web second screen as a systemd user service on Linux.

## 0.2.1 — 2026-12-22

- The web page carries the unofficial-fan-project disclaimer in its footer.

## 0.2.0 — 2026-12-22

- `starlemetry web`: a glanceable web dashboard for a phone or second monitor (Player, Vehicle, Combat, Game, Raw; Auto picks by whether you sit in a vehicle), fed live or from `--replay`.

## 0.1.0

- `record`, `schema` and `dash`.
