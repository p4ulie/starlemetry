#!/bin/sh
# Install or remove the starlemetry-web systemd user service: service.sh install|uninstall
set -eu
ctl=${SYSTEMCTL:-systemctl}
unit="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/starlemetry-web.service"
root=$(cd "$(dirname "$0")/.." && pwd)

# systemd quoting: wrap in "", escape \ and ", double %
q() { printf '"%s"' "$(printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/%/%%/g' -e 's/\$/$$/g')"; }

case "${1:-}" in
install)
  if [ ! -f "${SC_EXE:-}" ]; then
    echo "set SC_EXE to the path of StarCitizen.exe (.../StarCitizen/LIVE/Bin64/StarCitizen.exe)" >&2
    exit 1
  fi
  bin=${STARLEMETRY_BIN:-$root/.venv/bin/starlemetry}
  if [ ! -x "$bin" ]; then
    echo "$bin not found: run \`uv venv && uv pip install -e .\` first" >&2
    exit 1
  fi
  sc=$(realpath "$SC_EXE")
  mkdir -p "$(dirname "$unit")"
  cat > "$unit" <<UNIT
[Unit]
Description=starlemetry web second screen

[Service]
ExecStart=$(q "$bin") $(q web) $(q --exe) $(q "$sc")${STARLEMETRY_BIND:+ $(q --bind) $(q "$STARLEMETRY_BIND")}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
UNIT
  "$ctl" --user daemon-reload
  "$ctl" --user enable starlemetry-web
  "$ctl" --user restart starlemetry-web
  ;;
uninstall)
  "$ctl" --user disable --now starlemetry-web || true
  rm -f "$unit"
  "$ctl" --user daemon-reload
  ;;
*) echo "usage: $0 install|uninstall" >&2; exit 2 ;;
esac
