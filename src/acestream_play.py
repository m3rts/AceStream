#!/usr/bin/env python3
"""Ace Stream -> Docker -> VLC engine. Standard library only."""

import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CONTAINER = "acelink-stream"
IMAGE = "blaiseio/acelink"
PORT = 6878
VLC = "/Applications/VLC.app"
VLC_BIN = VLC + "/Contents/MacOS/VLC"
DOCKER_APP = "/Applications/Docker.app"

SUPPORT = Path.home() / "Library/Application Support/AceStreamPlayer"
CONFIG = SUPPORT / "config.json"
LOG = Path.home() / "Library/Logs/AceStream Player.log"

HASH = re.compile(r"[0-9a-fA-F]{40}")
DOCKER = shutil.which("docker") or "/usr/local/bin/docker"
if not Path(DOCKER).is_file():
    DOCKER = "/Applications/Docker.app/Contents/Resources/bin/docker"
CURL = shutil.which("curl") or "/usr/bin/curl"
NORDVPN_APP = "/Applications/NordVPN.app"
NORDVPN_CLI = shutil.which("nordvpn")
OSASCRIPT = "/usr/bin/osascript"


def log(m):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.open("a").write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {m}\n")


def env():
    e = os.environ.copy()
    e["PATH"] = os.pathsep.join([
        "/usr/local/bin", "/opt/homebrew/bin",
        "/Applications/Docker.app/Contents/Resources/bin",
        "/usr/bin", "/bin", "/usr/sbin", "/sbin", e.get("PATH", ""),
    ])
    return e


def _as_escape(text):
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _run_osascript(script):
    return subprocess.run(
        [OSASCRIPT, "-"], input=script, capture_output=True, text=True, check=False)


def notify(t, m):
    _run_osascript(f'display notification "{_as_escape(m)}" with title "{_as_escape(t)}"')


def run(c, check=True):
    log("run: " + " ".join(c))
    return subprocess.run(c, check=check, capture_output=True, text=True, env=env())


def load_config():
    try:
        return json.loads(CONFIG.read_text())
    except Exception:
        return {}


def save_config(d):
    try:
        SUPPORT.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(d, indent=2))
    except Exception as e:
        log(f"config save failed: {e}")


def vpn_config():
    defaults = {
        "country": "",
        "wait_timeout": 90,
    }
    cfg = load_config().get("vpn", {})
    return {**defaults, **cfg}


def playback_config():
    defaults = {
        "network_caching_ms": 3000,
        "live_caching_ms": 3000,
        "audio_desync_ms": 0,
        "cast_audio_desync_ms": 800,
        "cast_quality": 3,
    }
    cfg = load_config().get("playback", {})
    return {**defaults, **cfg}


def save_playback_config(updates):
    cfg = load_config()
    cfg.setdefault("playback", {}).update(updates)
    save_config(cfg)


def sync_settings_dialog():
    p = playback_config()

    def ask(title, prompt, default):
        r = _run_osascript(f'''try
  set r to display dialog "{_as_escape(prompt)}" default answer "{default}" buttons {{"Cancel", "Save"}} default button "Save" with title "{_as_escape(title)}"
  if button returned of r is "Save" then return text returned of r
  return ""
on error
  return ""
end try''')
        return (r.stdout or "").strip()

    cast = ask(
        "AceStream Sync",
        "Cast audio delay (ms). Positive delays audio to match video on TV. Try 800 if audio is ahead:",
        str(int(p["cast_audio_desync_ms"])),
    )
    if cast == "":
        return False
    play = ask(
        "AceStream Sync",
        "Play-on-Mac audio delay (ms). Positive delays audio. Usually 0:",
        str(int(p["audio_desync_ms"])),
    )
    if play == "":
        return False
    try:
        cast_ms = int(cast)
        play_ms = int(play)
    except ValueError:
        raise ValueError("Delay values must be numbers (milliseconds)")
    save_playback_config({
        "cast_audio_desync_ms": cast_ms,
        "audio_desync_ms": play_ms,
    })
    notify("AceStream", f"Sync saved: cast {cast_ms}ms, play {play_ms}ms")
    return True


def vlc_stream_args(stream, *, cast_ip=None, pip=False):
    """Build VLC argv for play, PiP, or Chromecast cast (transcode fallback)."""
    p = playback_config()
    args = [
        VLC_BIN, stream,
        f"--network-caching={int(p['network_caching_ms'])}",
        f"--live-caching={int(p['live_caching_ms'])}",
        "--avcodec-hw=videotoolbox",
    ]
    if cast_ip:
        desync = int(p["cast_audio_desync_ms"])
        args.append("--clock-synchro=0")
        if desync:
            args.append(f"--audio-desync={desync}")
        args.extend([
            "--sout-chromecast-audio-passthrough",
            "--sout", f"#chromecast{{ip={cast_ip}}}",
            "--demux-filter=demux_chromecast",
            f"--sout-chromecast-conversion-quality={int(p['cast_quality'])}",
        ])
    else:
        desync = int(p["audio_desync_ms"])
        if desync:
            args.append(f"--audio-desync={desync}")
        if pip:
            args.extend([
                "--video-on-top", "--qt-minimal-view",
                "--width=480", "--height=270",
            ])
    return args


def launch_vlc(stream, pip=False):
    args = vlc_stream_args(stream, pip=pip)
    log("launch vlc: " + " ".join(args[1:]))
    subprocess.Popen(
        args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, start_new_session=True)


def launch_vlc_cast(stream, ip):
    args = vlc_stream_args(stream, cast_ip=ip)
    log("launch cast: " + " ".join(args[1:]))
    subprocess.Popen(
        args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, start_new_session=True)


def _vpn_interface():
    r = run(["route", "-n", "get", "default"], check=False)
    if r.returncode != 0:
        return None
    for line in r.stdout.splitlines():
        if line.strip().startswith("interface:"):
            iface = line.split(":", 1)[1].strip()
            if iface.startswith("utun"):
                ir = run(["ifconfig", iface], check=False)
                if re.search(r"\tinet \d", ir.stdout):
                    return iface
    return None


def vpn_connected():
    return _vpn_interface() is not None


def vpn_status():
    if not vpn_connected():
        return "Not connected"
    ip = run([CURL, "-s", "--max-time", "3", "ifconfig.me"], check=False).stdout.strip()
    return f"Connected (exit IP: {ip})" if ip else "Connected"


def wait_for_vpn(timeout, s=lambda m: None):
    s("Waiting for VPN…")
    end = time.time() + timeout
    while time.time() < end:
        if vpn_connected():
            msg = vpn_status()
            s(msg)
            notify("AceStream", msg)
            return True
        time.sleep(2)
    return False


def _prompt_vpn_manual(country=None):
    target = _as_escape(country or "your preferred country")
    r = _run_osascript(f'''try
  set r to display dialog "Connect to {target} in NordVPN, then click Continue." buttons {{"Cancel", "Continue"}} default button "Continue" with title "AceStream VPN"
  return button returned of r
on error
  return "Cancel"
end try''')
    return (r.stdout or "").strip() == "Continue"


def connect_vpn(s=lambda m: None, country=None):
    if vpn_connected():
        s(vpn_status())
        return True
    if not Path(NORDVPN_APP).is_dir() and not NORDVPN_CLI:
        raise RuntimeError("NordVPN not found. Install NordVPN or connect a VPN manually.")

    cfg = vpn_config()
    country = (country or cfg.get("country") or "").strip()
    timeout = int(cfg.get("wait_timeout", 90))

    if NORDVPN_CLI:
        s("Connecting via nordvpn CLI…")
        args = [NORDVPN_CLI, "connect"]
        if country:
            args.append(country)
        run(args, check=False)
        if wait_for_vpn(timeout, s):
            return True

    if Path(NORDVPN_APP).is_dir():
        s("Opening NordVPN…")
        subprocess.run(["open", "-a", NORDVPN_APP], check=False)
        time.sleep(2)
        if wait_for_vpn(15, s):
            return True
        notify("AceStream", "Connect in NordVPN, then click Continue.")
        if not _prompt_vpn_manual(country or None):
            raise RuntimeError("VPN connection cancelled.")
        if wait_for_vpn(timeout, s):
            return True

    raise TimeoutError("VPN did not connect in time. Connect manually in NordVPN and try again.")


def disconnect_vpn(s=lambda m: None):
    if not vpn_connected():
        s("VPN not connected")
        return
    if NORDVPN_CLI:
        run([NORDVPN_CLI, "disconnect"], check=False)
    elif Path(NORDVPN_APP).is_dir():
        subprocess.run(["open", "-a", NORDVPN_APP], check=False)
        notify("AceStream", "Disconnect in the NordVPN app.")
    end = time.time() + 30
    while time.time() < end:
        if not vpn_connected():
            s("VPN disconnected")
            notify("AceStream", "VPN disconnected.")
            return
        time.sleep(1)
    s("VPN may still be connected — check NordVPN app")


def ensure_vpn(s=lambda m: None, country=None):
    if vpn_connected():
        s(vpn_status())
        return True
    s("Connecting VPN…")
    notify("AceStream", "Connecting NordVPN…")
    return connect_vpn(s, country=country)


def warn_vpn_cast(s=lambda m: None):
    if not vpn_connected():
        return
    s("VPN active — allow local network in NordVPN if casting fails.")
    notify(
        "AceStream",
        "Casting with VPN: turn off 'Stay invisible on local network' in NordVPN.",
    )


def parse_hash(link):
    t = link.strip()
    if not t:
        raise ValueError("Link is empty")
    if t.startswith("acestream://"):
        t = t[len("acestream://"):].split("?")[0].strip("/")
    m = HASH.search(t)
    if not m:
        raise ValueError(f"No Ace Stream hash found in: {link!r}")
    return m.group(0).lower()


def url(h):
    return f"http://127.0.0.1:{PORT}/ace/getstream?id={h}"


def docker_up():
    if not Path(DOCKER).is_file():
        raise RuntimeError("Docker CLI not found. Install Docker Desktop.")
    return run([DOCKER, "info"], check=False).returncode == 0


def start_docker(s):
    if docker_up():
        s("Docker already running")
        return
    s("Starting Docker Desktop…")
    notify("AceStream", "Starting Docker (1-2 min)…")
    if subprocess.run(["open", "-a", DOCKER_APP], check=False).returncode != 0:
        raise RuntimeError("Could not open Docker Desktop.")
    end = time.time() + 150
    while time.time() < end:
        if docker_up():
            s("Docker ready")
            notify("AceStream", "Docker ready.")
            return
        time.sleep(2)
    raise TimeoutError("Docker did not start in time.")


def container_up():
    return CONTAINER in run([DOCKER, "ps", "--filter", f"name={CONTAINER}", "--format", "{{.Names}}"], check=False).stdout


def start_container(s):
    if container_up():
        s("Engine already running")
        return
    s("Starting Ace Stream engine…")
    run([DOCKER, "run", "-d", "--platform=linux/amd64", "--rm", "--name", CONTAINER,
         "-p", f"{PORT}:{PORT}", IMAGE])
    s("Engine started")


def wait_api(s):
    s("Waiting for Ace Stream API…")
    end = time.time() + 60
    while time.time() < end:
        r = run([CURL, "-s", f"http://127.0.0.1:{PORT}/webui/api/service?method=get_version"], check=False)
        if r.returncode == 0 and '"version"' in r.stdout:
            s("API ready")
            return
        time.sleep(2)
    raise TimeoutError("Ace Stream API did not respond")


def _ensure_engine(s):
    start_docker(s)
    start_container(s)
    wait_api(s)


def close_vlc(s=lambda m: None):
    result = subprocess.run(["pgrep", "-x", "VLC"], capture_output=True, text=True)
    if result.returncode != 0:
        return
    s("Closing previous VLC…")
    subprocess.run(["pkill", "-x", "VLC"], check=False)
    time.sleep(2)


def stop_engine(s):
    if not container_up():
        s("Engine not running")
        return
    s("Stopping engine…")
    run([DOCKER, "stop", CONTAINER], check=False)
    s("Engine stopped")


def play(link, s=lambda m: None, pip=False, use_vpn=False):
    h = parse_hash(link)
    s(f"Hash {h[:8]}…")
    if use_vpn:
        ensure_vpn(s)
    close_vlc(s)
    _ensure_engine(s)
    stream = url(h)
    if pip:
        s("Opening VLC (Picture-in-Picture)…")
        launch_vlc(stream, pip=True)
    else:
        s("Opening VLC…")
        launch_vlc(stream)
    notify("AceStream", "Stream opened in VLC. Buffering can take 30-60s. J/K keys adjust audio sync.")
    s("Done")
    return stream


def prepare(link, s=lambda m: None, use_vpn=False):
    h = parse_hash(link)
    s(f"Hash {h[:8]}…")
    if use_vpn:
        ensure_vpn(s)
    close_vlc(s)
    _ensure_engine(s)
    stream = url(h)
    s("Ready")
    log(f"prepare complete: {stream}")
    return stream


def _lan_ip():
    """Physical LAN address — not the VPN tunnel IP."""
    r = run(["ifconfig"], check=False)
    candidates = []
    for block in re.split(r"\n(?=[a-z0-9]+:)", r.stdout):
        m = re.match(r"^(en\d+):", block)
        if not m:
            continue
        im = re.search(r"\n\tinet (\d+\.\d+\.\d+\.\d+)", block)
        if im:
            ip = im.group(1)
            if not ip.startswith("127."):
                candidates.append((m.group(1), ip))
    for pref in ("en0", "en1"):
        for iface, ip in candidates:
            if iface == pref:
                return ip
    if candidates:
        return candidates[0][1]
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.1.1", 80))
        return s.getsockname()[0]
    except OSError:
        return "192.168.1.1"
    finally:
        s.close()


def _probe(ip):
    try:
        with socket.create_connection((ip, 8008), timeout=0.4):
            pass
    except Exception:
        return None
    try:
        with urllib.request.urlopen(f"http://{ip}:8008/setup/eureka_info", timeout=2.0) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
            name = data.get("name") or data.get("device_info", {}).get("ssdp_udn") or ip
            return (str(name), ip)
    except Exception:
        return ("Cast device", ip)


def discover_chromecasts(s=lambda m: None):
    base = ".".join(_lan_ip().split(".")[:3])
    s("Scanning network for cast devices…")
    targets = [f"{base}.{i}" for i in range(1, 255)]
    found = []
    with ThreadPoolExecutor(max_workers=80) as ex:
        for res in ex.map(_probe, targets):
            if res:
                found.append(res)
    log(f"discovered casts: {found}")
    return found


def cast(link, ip, s=lambda m: None, use_vpn=False):
    h = parse_hash(link)
    s(f"Hash {h[:8]}…")
    if use_vpn:
        ensure_vpn(s)
        warn_vpn_cast(s)
    close_vlc(s)
    _ensure_engine(s)
    if not Path(VLC_BIN).is_file():
        raise RuntimeError("VLC not found at /Applications/VLC.app")
    stream = url(h)
    s(f"Casting to {ip}…")
    launch_vlc_cast(stream, ip)
    cfg = load_config()
    cfg["last_cast_ip"] = ip
    save_config(cfg)
    notify("AceStream", f"Casting to TV ({ip}). Buffering 30-60s.")
    s("Casting")
    return ip


def read_link_from_path(p):
    return open(p, encoding="utf-8", errors="replace").read().strip()
