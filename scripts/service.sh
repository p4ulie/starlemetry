#!/bin/sh
# Install or remove the starlemetry-web systemd user service: service.sh install|uninstall
set -eu
ctl=${SYSTEMCTL:-systemctl}
unit="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/starlemetry-web.service"
root=$(cd "$(dirname "$0")/.." && pwd)

# systemd quoting: wrap in "", escape \ and ", double %
q() { printf '"%s"' "$(printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/%/%%/g')"; }

case "${1:-}" in
install)
  if [ ! -f "${SC_EXE:-}" ]; then
    echo "set SC_EXE to the path of StarCitizen.exe (.../StarCitizen/PTU/Bin64/StarCitizen.exe)" >&2
    exit 1
  fi
  mkdir -p "$(dirname "$unit")"
  cat > "$unit" <<UNIT
[Unit]
Description=starlemetry web second screen

[Service]
ExecStart=$(q "$root/.venv/bin/starlemetry") $(q web) $(q --exe) $(q "$SC_EXE") $(q --bind) $(q "${STARLEMETRY_BIND:-0.0.0.0}")
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
UNIT
  "$ctl" --user daemon-reload
  "$ctl" --user enable --now starlemetry-web
  ;;
uninstall)
  "$ctl" --user disable --now starlemetry-web || true
  rm -f "$unit"
  "$ctl" --user daemon-reload
  ;;
*) echo "usage: $0 install|uninstall" >&2; exit 2 ;;
esac
