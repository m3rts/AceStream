# AceStream for macOS

Double-click macOS app to play `acestream://` links in VLC or cast to a Chromecast / Mi TV Stick on your local network.

Ace Stream does not run natively on macOS. This project runs the [blaiseio/acelink](https://github.com/blaise-io/acelink) engine in Docker, then opens the HTTP stream in VLC.

## Requirements

- macOS 12+
- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- [VLC](https://www.videolan.org/vlc/) at `/Applications/VLC.app`
- Python 3 (included with macOS or Homebrew)

## Install

```bash
git clone https://github.com/m3rts/AceStream.git
cd AceStream
chmod +x install.sh
./install.sh
```

This installs:

- Engine scripts → `~/Library/Application Support/AceStreamPlayer/`
- App bundle → `~/Applications/AceStream.app`

First launch: if macOS blocks the unsigned app, right-click **AceStream** → **Open** → **Open**.

## Use

1. Double-click **AceStream**
2. Choose an action:
   - **Play in VLC** — watch on your Mac
   - **Picture-in-Picture** — small always-on-top VLC window
   - **Cast to TV** — scans Wi‑Fi for Chromecast devices (e.g. Mi TV Stick)
   - **Play in VLC (VPN)** / **Cast to TV (VPN)** — connect NordVPN first, then stream
   - **Connect VPN** / **Disconnect VPN** — NordVPN control
   - **VPN Settings** — preferred country (empty = quick connect)
   - **Stop Playback** — quit VLC
   - **Stop Engine** — stop the Docker container
3. Paste your `acestream://` link
4. Wait 30–60 seconds for buffering

Docker starts automatically if it is not already running (may take 1–2 minutes on cold start).

## NordVPN

Requires [NordVPN for macOS](https://nordvpn.com/download/) at `/Applications/NordVPN.app`.

**Play with VPN** — connects NordVPN (quick connect or your saved country), then starts the Ace Stream engine. Peer traffic exits via the VPN.

**Cast with VPN** — same, but casting still uses your local Wi‑Fi. If no TVs are found while VPN is on:

1. Open NordVPN → **Settings**
2. Turn **off** “Stay invisible on local network” (allow LAN access)
3. Try again

Set a default country via **VPN Settings** in the app menu. Config is stored in `~/Library/Application Support/AceStreamPlayer/config.json`.

If auto-connect does not work, NordVPN opens and you are prompted to connect manually — click **Continue** once connected.

```bash
PY="$HOME/Library/Application Support/AceStreamPlayer/cli.py"

python3 "$PY" --vpn-status
python3 "$PY" --vpn-connect --vpn-country Netherlands
python3 "$PY" --vpn 'acestream://YOUR_HASH'
python3 "$PY" --vpn --cast --ip 192.168.1.39 'acestream://YOUR_HASH'
python3 "$PY" --vpn-disconnect
```

## CLI

```bash
PY="$HOME/Library/Application Support/AceStreamPlayer/cli.py"

# Play in VLC
python3 "$PY" 'acestream://YOUR_HASH'

# Picture-in-Picture
python3 "$PY" --pip 'acestream://YOUR_HASH'

# Cast to a known TV IP
python3 "$PY" --cast --ip 192.168.1.39 'acestream://YOUR_HASH'

# Stop engine
python3 "$PY" --stop
```

## How it works

```
Ace Stream peers (internet)
        ↓
Docker — blaiseio/acelink on port 6878
        ↓
http://127.0.0.1:6878/ace/getstream?id=<hash>
        ↓
VLC (play / PiP / Chromecast cast)
        ↓
TV (optional)
```

## Troubleshooting

**VLC opens but no video** — the stream source may be offline (0 peers). Try a live link.

**Cast finds no TVs** — Mac and TV must be on the same Wi‑Fi (not guest network). With NordVPN on, disable “Stay invisible on local network” so the app can reach your TV.

**Switching streams** — use **Stop Playback** before starting a new link. The free Ace Stream engine handles one stream at a time.

**Audio/video out of sync when casting** — use **Sync Settings** to adjust cast delay, or press **J** / **K** in VLC while playing (J = audio earlier, K = audio later).

**Logs** — `~/Library/Logs/AceStream Player.log`

## License

MIT — see [LICENSE](LICENSE).
