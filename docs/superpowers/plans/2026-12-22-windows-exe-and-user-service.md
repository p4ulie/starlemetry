# Windows exe and user service Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a double-click Windows `starlemetry.exe` built in CI, and a mise-installed systemd user service on Linux.

**Architecture:** `cli.main` gains a no-argument path (`find_exe` + `web` + `webbrowser.open`); a PyInstaller
spec-less build in a GitHub Actions Windows job; mise tasks write and manage a systemd user unit.

**Tech Stack:** Python stdlib, PyInstaller (CI only), GitHub Actions, systemd user units, mise.

**Spec:** `docs/superpowers/specs/2026-12-22-windows-exe-and-user-service-design.md`

## Global Constraints

- No new runtime dependency. Tests: `.venv/bin/pytest -q`, all pass before each commit.
- Never `git tag`, never push. The owner pushes/releases.
- Defaults unchanged: `--bind 127.0.0.1`, `--web-port 2943` for the CLI; the service binds `${STARLEMETRY_BIND:-0.0.0.0}`.
- Commit trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
  `Claude-Session: https://claude.ai/code/session_016tjmpg8NHaJuhDNRKi1fHf`.

## Review Focus

1. No-arg run on Linux/macOS (no drive letters) with `SC_EXE` unset must print the tried paths and exit non-zero,
   not crash; the Enter-wait must not hang tests or non-interactive runs (only wait when stdin is a TTY).
2. `SC_EXE` set to a missing file must not be silently accepted.
3. `service:install` with `SC_EXE` unset must fail before writing anything; paths with spaces in `SC_EXE` or the
   checkout must survive in the unit file (systemd quoting).
4. The bundled `static/index.html` must resolve inside the PyInstaller one-file bundle (`importlib.resources`
   works there only if the data file is added with `--collect-data starlemetry` or `--add-data`).
5. The workflow must not create a release on `workflow_dispatch`.

---

### Task 1: Double-click mode, Windows build workflow, README

**Files:**
- Modify: `src/starlemetry/cli.py`; Test: `tests/test_starlemetry.py`
- Create: `.github/workflows/windows.yml`
- Modify: `README.md`, `CHANGELOG.md` (`## 0.3.0 — 2026-12-22`), `pyproject.toml` (0.3.0)

**Interfaces:**
- Produces: `candidates(env: Mapping[str, str], drives: Iterable[str]) -> list[Path]` (ordered: `SC_EXE` first if set,
  then per drive PTU/LIVE under both folder layouts from the spec); `find_exe(env=os.environ, drives=<C..Z on
  Windows, [] elsewhere>) -> tuple[Path | None, list[Path]]` (first existing candidate, and the list tried).
  `main([])` → if found: print the URL, `webbrowser.open("http://127.0.0.1:2943/")` once the server is bound, serve
  `web` with defaults; else print tried paths + `--exe` hint, wait for Enter only if `sys.stdin.isatty()`, exit 2.

- [ ] **Step 1: Failing tests** — `test_candidates_order` (env `SC_EXE=X`, drives `["C:","D:"]` → first is `X`,
  then `C:\Program Files\Roberts Space Industries\StarCitizen\PTU\Bin64\StarCitizen.exe` before the LIVE one,
  and all C: paths before D:); `test_find_exe_picks_first_existing` (tmp files; second candidate exists → returned);
  `test_noarg_not_found_exits` (`cli.main([])` with empty env and no drives, stdin not a TTY → `SystemExit` code 2,
  stderr/stdout lists the tried paths); `test_noarg_found_starts_web` (monkeypatch `find_exe` to return a fake exe
  path, `schema.load`/`response_class` to the `_cls` helper's class, `web.serve` to record args,
  `webbrowser.open` to record the URL → serve called with bind `127.0.0.1`, port 2943; URL recorded).
- [ ] **Step 2: Run, see red.**
- [ ] **Step 3: Implement.** `main` treats an empty argv (after `sys.argv[1:]`) as the no-arg path; argparse's
  `required=True` on subcommands stays for every other case. Open the browser from a `threading.Timer(1.0, ...)`
  or after bind — implementer's choice, keep it simple. Windows drive list: `string.ascii_uppercase[2:]` with `":"`.
- [ ] **Step 4: Workflow** — `windows.yml`: `on: {push: {tags: ["v*"]}, workflow_dispatch: {}}`; job on
  `windows-latest`: setup-python 3.12, `pip install . pyinstaller`, `pyinstaller --onefile --name starlemetry
  --collect-data starlemetry src/starlemetry/__main__.py` (create `src/starlemetry/__main__.py` calling
  `cli.main()`), smoke test `dist\starlemetry.exe --help`, upload artifact `starlemetry-windows`, and on tag only
  (`if: startsWith(github.ref, 'refs/tags/')`) attach `dist/starlemetry.exe` to the release with
  `softprops/action-gh-release@v2` (permissions `contents: write`). Validate YAML parses with
  `python -c "import yaml"` if available, else by eye; `actionlint` if installed.
- [ ] **Step 5: README + CHANGELOG + version.** README "Windows: download and run" per the spec.
- [ ] **Step 6: Full suite, commit** — "Double-click mode and a Windows exe build".

### Task 2: systemd user service through mise

**Files:**
- Create: `scripts/service.sh` (install | uninstall), executable
- Modify: `mise.toml` (tasks `service:install`, `service:uninstall`, `service:logs`), `README.md` ("Linux: run as a user service"), `CHANGELOG.md` (same 0.3.0 entry)

**Interfaces:**
- Consumes: nothing from Task 1.
- `scripts/service.sh install`: requires `SC_EXE` (exit 1 with a message before writing anything if unset or not a
  file); writes `${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/starlemetry-web.service` with
  `Description=starlemetry web second screen`, `ExecStart=` the absolute `.venv/bin/starlemetry` of this checkout,
  `web --exe <SC_EXE> --bind <STARLEMETRY_BIND or 0.0.0.0>` — each argument double-quoted for systemd (escape `\`
  and `"`; `%` → `%%`), `Restart=on-failure`, `RestartSec=5`, `[Install] WantedBy=default.target`; then
  `systemctl --user daemon-reload` and `systemctl --user enable --now starlemetry-web`. Honour `SYSTEMCTL` env
  (default `systemctl`) so tests can stub it. `uninstall`: `disable --now`, remove the file, `daemon-reload`.

- [ ] **Step 1: Failing test** `test_service_install_writes_unit` in `tests/test_starlemetry.py`: run the script with
  `XDG_CONFIG_HOME=tmp`, `SC_EXE=<tmp file with a space in its path>`, `SYSTEMCTL=true` (or a stub script that
  logs its args) → unit exists, `ExecStart` contains the quoted exe path and `--bind "0.0.0.0"`; and
  `test_service_install_needs_sc_exe` (unset → exit code 1, no unit file).
- [ ] **Step 2: Red. Step 3: Implement. Step 4: Green.**
- [ ] **Step 5: Verify for real** only with the owner's say-so — not in this task: do NOT run install against the
  real systemd. The stub covers it.
- [ ] **Step 6: Docs, full suite, commit** — "User service through mise".
