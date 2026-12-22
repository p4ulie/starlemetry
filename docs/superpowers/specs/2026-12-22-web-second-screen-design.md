# starlemetry web — glanceable second screen

## Intent

A browser page to glance at while playing: a phone or tablet beside the monitor, showing the state of the
player and of the vehicle they sit in, in large readable type. Not for analysis after the flight.

## Goals

- `starlemetry web` serves one page and pushes every decoded frame to it live (or from `--replay LOG`).
- Pages: **Player · Vehicle · Combat · Game · Raw**, with **Auto** as the default: Vehicle when the frame has
  vehicle data, Player otherwise. Tapping a page pins it; tapping Auto releases it.
- Portrait phone first, dark, large type; works on a desktop browser too.

## Non-goals

Charts, history, sound alerts, triggering game actions, authentication.

## Anti-goals

- A page that breaks when a patch changes the schema: every missing field shows `—`.
- A build step or a JS framework.
- A new Python dependency.

## Pages

- **Vehicle** (top to bottom): name and manufacturer; speed and altitude as big numbers (radar altitude,
  vertical speed, heading smaller); hydrogen and quantum fuel bars; hull and shields bars; annunciators
  (PWR WPN THR SHLD COOL QDRV RADR PROX HIT MISL) as a row of chips coloured by their state; quantum travel
  strip (state, spool, ETA, remaining distance) shown only when not idle; gear, landed, master mode.
- **Player**: health, oxygen, hunger, thirst, body temperature bars; heart rate; location breadcrumb
  (`hierarchy` display names joined by ›) with an armistice badge and jurisdiction; CrimeStat; aUEC; tracked
  contract title and current objective with completed/total.
- **Combat**: weapons list (name, powered, ready), preset name, countermeasures and amounts.
- **Game**: FPS, frame/main/render/GPU ms, VRAM used/budget, ping, packet loss, server FPS, shard name.
- **Raw**: the whole decoded frame as an indented tree.

## Behaviour

- Bars: amber below 30 %, red below 15 % of max.
- A "stale" banner after 3 s without a frame; the browser's EventSource reconnects on its own.
- Enum values are shown with their type prefix stripped and title-cased
  (`ACTOR_LOCOMOTION_STATE_ON_FOOT` → `On foot`).

## How (decided)

- Server: stdlib `http.server.ThreadingHTTPServer`; `/` serves a packaged static `index.html`, `/events` is a
  Server-Sent Events stream of frames decoded with `MessageToDict` (proto field names, defaults included).
  New clients get the latest frame at once.
- CLI mirrors `dash`: `--exe | --protoset`, `--replay | --host/--port`, `--passphrase`, plus
  `--bind` (default `127.0.0.1`; `0.0.0.0` for a phone on the LAN) and `--web-port` (default 2943).

## Left to the builder

Exact layout, sizes and colours within the above; how the replay pacing is shared with `dash`.

## Approaches considered

- **stdlib server + SSE + one HTML file** — chosen: no dependencies, phone-friendly, works with replay.
- Grafana / time-series DB — needs a database, heavy on a phone, built for history rather than glancing.
- The existing terminal UI — not readable from across the desk.
