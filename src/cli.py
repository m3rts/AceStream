#!/usr/bin/env python3
"""CLI for AceStream engine."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acestream_play as p


def main():
    ap = argparse.ArgumentParser(description="Open or cast an Ace Stream link.")
    ap.add_argument("link", nargs="?", help="acestream:// link, 40-char hash, or .txt file")
    ap.add_argument("--pip", action="store_true", help="Picture-in-Picture (always on top)")
    ap.add_argument("--cast", action="store_true", help="Cast to a TV on the network")
    ap.add_argument("--ip", help="TV IP for --cast (skips auto-detect)")
    ap.add_argument("--prepare", action="store_true", help="Start engine only, print stream URL")
    ap.add_argument("--stop", action="store_true", help="Stop the Ace Stream engine")
    ap.add_argument("--vpn", action="store_true", help="Connect NordVPN before streaming")
    ap.add_argument("--vpn-connect", action="store_true", help="Connect NordVPN only")
    ap.add_argument("--vpn-disconnect", action="store_true", help="Disconnect NordVPN")
    ap.add_argument("--vpn-status", action="store_true", help="Show VPN status")
    ap.add_argument("--vpn-country", help="Country for --vpn-connect (overrides config)")
    ap.add_argument("--sync-settings", action="store_true", help="Adjust A/V sync delays")
    a = ap.parse_args()

    try:
        if a.sync_settings:
            p.sync_settings_dialog()
            return 0
        if a.vpn_status:
            print(p.vpn_status())
            return 0
        if a.vpn_connect:
            p.connect_vpn(print, country=a.vpn_country)
            return 0
        if a.vpn_disconnect:
            p.disconnect_vpn(print)
            return 0
        if a.stop:
            p.stop_engine(print)
            return 0
        if a.prepare:
            if not a.link:
                ap.error("link required for --prepare")
            link = a.link
            if Path(link).is_file():
                link = p.read_link_from_path(link)
            print(p.prepare(link, print, use_vpn=a.vpn))
            return 0
        if not a.link:
            ap.error("a link is required unless --stop is given")
        link = a.link
        if Path(link).is_file():
            link = p.read_link_from_path(link)

        if a.cast:
            ip = a.ip
            if not ip:
                devices = p.discover_chromecasts(print)
                if not devices:
                    print("Error: no cast devices found", file=sys.stderr)
                    return 1
                ip = devices[0][1]
                print(f"Using {devices[0][0]} ({ip})")
            print(p.cast(link, ip, print, use_vpn=a.vpn))
        else:
            print(p.play(link, print, pip=a.pip, use_vpn=a.vpn))
        return 0
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
