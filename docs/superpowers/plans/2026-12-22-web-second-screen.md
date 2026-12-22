# starlemetry web Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `starlemetry web` serves a glanceable phone dashboard of live (or replayed) telemetry.

**Architecture:** `src/starlemetry/web.py` decodes frames to JSON and fans the latest one out over
Server-Sent Events from a stdlib `ThreadingHTTPServer`; `src/starlemetry/static/index.html` is one
self-contained page (inline CSS + JS) that renders the five pages from those JSON frames.

**Tech Stack:** Python ≥3.11 stdlib, protobuf `MessageToDict`, plain HTML/CSS/JS (EventSource).

**Spec:** `docs/superpowers/specs/2026-12-22-web-second-screen-design.md`

## Global Constraints

- No new Python dependency; no JS framework; no build step.
- Every missing field renders as `—`; the page never throws on a frame lacking a section.
- Bars: amber below 30 %, red below 15 % of max.
- Stale banner after 3 s without a frame.
- Enum display: strip the type prefix, sentence case (`ACTOR_LOCOMOTION_STATE_ON_FOOT` → `On foot`).
- CLI defaults: `--bind 127.0.0.1`, `--web-port 2943`.
- Commit trailer on every commit:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
  `Claude-Session: https://claude.ai/code/session_016tjmpg8NHaJuhDNRKi1fHf`.
- Tests: `.venv/bin/pytest -q` (all must pass before each commit). Tests build schemas with the existing
  `fake_fdp()` / `_cls()` helpers in `tests/test_starlemetry.py`; never commit a real protoset or recording.

## Review Focus

1. A client connecting before the first frame arrives must still get frames once they come (not hang on an
   empty "latest").
2. A browser disconnecting (phone sleeps) must not kill the server or the source thread
   (`BrokenPipeError`/`ConnectionResetError` swallowed per client).
3. An undecodable frame must not stop the stream; it is skipped (or sent as `{"error": ...}`) and later
   frames still arrive.
4. Enum values the page has never seen (a new patch) must still render via the generic prefix-strip.
5. Replay of a short log must keep serving the last frame after the log ends (server stays up).

---

### Task 1: Server and CLI

**Files:**
- Create: `src/starlemetry/web.py`
- Create: `src/starlemetry/static/index.html` (placeholder `<!doctype html><title>starlemetry</title>`; Task 2 fills it)
- Modify: `src/starlemetry/cli.py` (new `web` subparser; reuse the `dash` source/schema args and `_passphrase`)
- Modify: `pyproject.toml` (`[tool.setuptools.package-data] starlemetry = ["static/*"]`)
- Test: `tests/test_starlemetry.py`

**Interfaces:**
- Produces:
  - `frame_json(cls: type[Message], t: int, raw: bytes) -> str` — JSON object `{"t": <unix ms int>, "frame": <MessageToDict(preserving_proto_field_name=True, always_print_fields_with_no_presence=True)>}`; on decode error `{"t": ..., "error": "<msg>"}`.
  - `class Hub` — `publish(data: str) -> None`; `wait(after: int) -> tuple[int, str]` blocks until a frame with sequence number > `after` exists, returns `(seq, data)`. Built on `threading.Condition`.
  - `serve(cls, source: Iterable[tuple[int, bytes]], bind: str, port: int, replay: bool = False) -> None` — runs the source in a daemon thread publishing to a `Hub` (replay pacing as in `dash.run`: sleep `min(max(gap, 0), 1.0)` s), and serves forever. `GET /` → `static/index.html` (`text/html; charset=utf-8`), `GET /events` → `text/event-stream`, each frame as `data: <json>\n\n`, newest first then every later one; other paths 404.
  - `make_server(cls, source, bind, port, replay=False) -> ThreadingHTTPServer` — what `serve` uses; tests call it with port 0 and run `serve_forever` in a thread.
  - CLI: `starlemetry web (--exe EXE | --protoset FILE) [--replay LOG | --host H --port P] [--passphrase P] [--bind ADDR] [--web-port N]`; prints `http://<bind>:<port>/` on start.
  - The data contract for Task 2: each SSE `data:` line is the `frame_json` object above.

- [ ] **Step 1: Write the failing tests**

```python
def test_frame_json_decodes(tmp_path):
    cls = _cls(tmp_path); m = cls(); m.actor.vitals.health = 0.5
    d = json.loads(web.frame_json(cls, 2_000_000_000, m.SerializeToString()))
    assert d["t"] == 2000 and d["frame"]["actor"]["vitals"]["health"] == 0.5

def test_frame_json_bad_frame(tmp_path):
    assert "error" in json.loads(web.frame_json(_cls(tmp_path), 0, b"\xff\xff\xff"))

def test_hub_wait_blocks_until_publish():
    h = web.Hub(); threading.Timer(0.1, h.publish, ["x"]).start()
    assert h.wait(0) == (1, "x")

def test_web_serves_page_and_events(tmp_path):
    cls = _cls(tmp_path); m = cls(); m.actor.vitals.health = 0.25
    frames = [(1, b"\xff\xff\xff"), (2, m.SerializeToString())]   # bad frame first: stream must survive
    srv = web.make_server(cls, iter(frames), "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    assert b"<html" in urllib.request.urlopen(base + "/").read().lower()
    with urllib.request.urlopen(base + "/events", timeout=5) as r:
        lines = [r.readline() for _ in range(4)]
    datas = [json.loads(l[6:]) for l in lines if l.startswith(b"data: ")]
    assert datas[-1]["frame"]["actor"]["vitals"]["health"] == 0.25
    srv.shutdown()

def test_web_client_disconnect_keeps_server(tmp_path):
    # open /events, close it immediately, then a second client still gets a frame
    ...  # same setup as above; assert second urlopen("/events") yields a data line
```

(The last test's body follows the one above it: connect, `close()`, connect again, read until a `data:` line.)

- [ ] **Step 2: Run** `.venv/bin/pytest -q -k "web or frame_json or hub"` — expected FAIL (`web` missing).
- [ ] **Step 3: Implement `web.py`, the placeholder page, the CLI subparser and package-data.** Per-client write errors (`BrokenPipeError`, `ConnectionResetError`) end that client's handler only. Set `daemon_threads = True` on the server.
- [ ] **Step 4: Run** `.venv/bin/pytest -q` — expected all PASS.
- [ ] **Step 5: Commit** `git add -A src tests pyproject.toml && git commit` — "web command: telemetry frames over Server-Sent Events".

### Task 2: The page, docs and version

**Files:**
- Modify: `src/starlemetry/static/index.html` (the whole page)
- Modify: `README.md` (a `web` line in Commands, a short "Second screen" section: `--bind 0.0.0.0` for a phone, the same LAN warning as `external=1`)
- Create: `CHANGELOG.md` (`## 0.2.0 — 2026-12-22`: the web dashboard)
- Modify: `pyproject.toml` version `0.2.0`; `mise.toml` task `web` mirroring `dash`
- Create (scratch, not committed): a demo log generator, see Step 2

**Interfaces:**
- Consumes: Task 1's SSE contract (`{"t", "frame"}` or `{"t", "error"}`) from `GET /events`.
- Field paths used by the page are those of the real schema, e.g. `frame.actor.vitals.health.{current,max}`,
  `frame.actor.state.location.hierarchy[].display_name`, `frame.actor.state.location.armistice_zone`,
  `frame.actor.state.{crime_stat,uec_balance,player_name,locomotion}`,
  `frame.actor.state.tracked_contract.details.{title,current_objective.text,objectives_completed,objectives_total}`,
  `frame.vehicle.state.{name,manufacturer,health}`, `frame.vehicle.state.flight.instruments.{speed,altitude,radar_altitude,vertical_speed_indicator,heading,hydrogen_fuel,quantum_fuel}`,
  `frame.vehicle.state.shields.level`, `frame.vehicle.state.annunciators.{pwr,wpn,thr,shld,cool,qdrv,radr,prox,hit,misl}`,
  `frame.vehicle.state.flight.state.{gear,is_landed}`, `frame.vehicle.state.master_mode.mode`,
  `frame.vehicle.state.quantum_travel.{state,spool_ratio,eta_seconds,remaining_distance_m,destination.display_name}`,
  `frame.weapons.{preset_name,weapons[],countermeasures[]}`, `frame.game.debug.*`.
  Fuel, health and shield values with no `max` are ratios 0–1 (check against a vehicle frame; if they turn
  out to be percentages, scale accordingly and note it in a comment).

- [ ] **Step 1: Build the page** to the spec's Pages and Behaviour sections: tabs `Auto · Player · Vehicle · Combat · Game · Raw` (Auto = Vehicle when `frame.vehicle` is present and has a non-empty `state.name`, else Player; the choice persists in `localStorage`), one `get(obj, "a.b.c")` helper returning `undefined` on any missing step, `fmt(v)` → `—` for undefined/null, the enum prettifier, colour thresholds, stale banner (3 s), dark theme, `viewport` meta for phones.
- [ ] **Step 2: Verify in a browser.** Write `$SCRATCH/demo.py` that builds frames from the real protoset at `/tmp/claude-1000/s/849534504919/scratchpad/sc.protoset` (copy it into the session scratchpad first) — one on-foot frame and one in-vehicle frame with speed, altitude, fuel, shields, two annunciators set, quantum travel spooling, two weapons — and writes them to a log with `log.write`. Run `starlemetry web --protoset … --replay demo.jsonl --web-port 8793` and take headless screenshots at 390×844 with `chromium --headless --screenshot` for Auto (vehicle frame), Player and Raw. Expected: no `undefined`/`NaN` text, `—` where data is missing, bars coloured by threshold.
- [ ] **Step 3: Docs, changelog, version, mise task.**
- [ ] **Step 4: Run** `.venv/bin/pytest -q` — all PASS.
- [ ] **Step 5: Commit** — "Glanceable second-screen page for starlemetry web".
