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


def notify(t, m):
    subprocess.run(["osascript", "-e", f'display notification "{m}" with title "{t}"'],
                   check=False, capture_output=True)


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


def play(link, s=lambda m: None, pip=False):
    h = parse_hash(link)
    s(f"Hash {h[:8]}…")
    close_vlc(s)
    _ensure_engine(s)
    stream = url(h)
    if pip:
        s("Opening VLC (Picture-in-Picture)…")
        subprocess.run(
            ["open", "-na", VLC, "--args", stream,
             "--video-on-top", "--qt-minimal-view", "--width=480", "--height=270"],
            check=True)
    else:
        s("Opening VLC…")
        subprocess.run(
            ["osascript", "-e", f'tell application "VLC" to open location "{stream}"'],
            check=True)
    notify("AceStream", "Stream opened in VLC. Buffering can take 30-60s.")
    s("Done")
    return stream


def prepare(link, s=lambda m: None):
    h = parse_hash(link)
    s(f"Hash {h[:8]}…")
    close_vlc(s)
    _ensure_engine(s)
    stream = url(h)
    s("Ready")
    log(f"prepare complete: {stream}")
    return stream


def _local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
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
    base = ".".join(_local_ip().split(".")[:3])
    s("Scanning network for cast devices…")
    targets = [f"{base}.{i}" for i in range(1, 255)]
    found = []
    with ThreadPoolExecutor(max_workers=80) as ex:
        for res in ex.map(_probe, targets):
            if res:
                found.append(res)
    log(f"discovered casts: {found}")
    return found


def cast(link, ip, s=lambda m: None):
    h = parse_hash(link)
    s(f"Hash {h[:8]}…")
    close_vlc(s)
    _ensure_engine(s)
    if not Path(VLC_BIN).is_file():
        raise RuntimeError("VLC not found at /Applications/VLC.app")
    stream = url(h)
    s(f"Casting to {ip}…")
    subprocess.Popen(
        [VLC_BIN, stream,
         "--sout", f"#chromecast{{ip={ip}}}",
         "--demux-filter=demux_chromecast",
         "--sout-chromecast-conversion-quality=1"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True)
    cfg = load_config()
    cfg["last_cast_ip"] = ip
    save_config(cfg)
    notify("AceStream", f"Casting to TV ({ip}). Buffering 30-60s.")
    s("Casting")
    return ip


def read_link_from_path(p):
    return open(p, encoding="utf-8", errors="replace").read().strip()
