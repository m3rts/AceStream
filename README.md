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
   - **Stop Playback** — quit VLC
   - **Stop Engine** — stop the Docker container
3. Paste your `acestream://` link
4. Wait 30–60 seconds for buffering

Docker starts automatically if it is not already running (may take 1–2 minutes on cold start).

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

**Cast finds no TVs** — Mac and TV must be on the same Wi‑Fi (not guest network).

**Switching streams** — use **Stop Playback** before starting a new link. The free Ace Stream engine handles one stream at a time.

**Logs** — `~/Library/Logs/AceStream Player.log`

## License

MIT — see [LICENSE](LICENSE).
