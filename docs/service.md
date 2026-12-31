# Linux: run as a user service

Keep the web second screen running in the background (starts at login):

```sh
SC_EXE=/path/to/StarCitizen/LIVE/Bin64/StarCitizen.exe mise run service:install
mise run service:logs        # follow the log
mise run service:uninstall
```

It binds `0.0.0.0` (unless the options page says otherwise) so your phone can reach it; installing again replaces the unit and restarts the service. For a phone to connect, open TCP 2943 to your LAN only, e.g. `sudo ufw allow from 192.168.1.0/24 to any port 2943 proto tcp`. The service has no authentication and runs from every login: see the Security note under [Second screen](usage.md#second-screen). To keep it local-only, install with `STARLEMETRY_BIND=127.0.0.1`.
