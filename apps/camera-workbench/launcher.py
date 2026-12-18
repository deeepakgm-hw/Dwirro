import json
import socket
import struct
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
BIN_DIR = BASE_DIR / "bin"
CONFIG_PATH = BASE_DIR / "config.json"
GO2RTC_EXE = BIN_DIR / "go2rtc_windows_amd64.exe"
GO2RTC_YAML = BIN_DIR / "go2rtc.yaml"
UVICORN_EXE = BASE_DIR / ".venv" / "Scripts" / "uvicorn.exe"
PORTAL_URL = "http://127.0.0.1:8090"
TARGET_DID = 452362411


def is_port_open(host: str, port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.5)
    try:
        return s.connect_ex((host, port)) == 0
    finally:
        s.close()


def discover_camera_ip(target_did: int = TARGET_DID, timeout: float = 1.5) -> str | None:
    hello = bytes.fromhex("21310020" + "f" * 56)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(timeout)
    try:
        sock.sendto(hello, ("255.255.255.255", 54321))
        while True:
            try:
                data, addr = sock.recvfrom(1024)
                if len(data) >= 32 and data[:2] == b"\x21\x31":
                    did = struct.unpack(">I", data[8:12])[0]
                    if did == target_did:
                        return addr[0]
            except socket.timeout:
                break
    except Exception:
        pass
    finally:
        sock.close()
    return None


def update_ip_if_changed(new_ip: str) -> None:
    if CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if cfg.get("ip") != new_ip:
            cfg["ip"] = new_ip
            CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    if GO2RTC_YAML.exists():
        import re
        txt = GO2RTC_YAML.read_text(encoding="utf-8")
        updated = re.sub(r"@\d+\.\d+\.\d+\.\d+\?", f"@{new_ip}?", txt)
        if updated != txt:
            GO2RTC_YAML.write_text(updated, encoding="utf-8")


def main() -> None:
    # 1. Start go2rtc if not already listening on 1984
    if not is_port_open("127.0.0.1", 1984) and GO2RTC_EXE.exists():
        subprocess.Popen(
            [str(GO2RTC_EXE)],
            cwd=str(BIN_DIR),
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        time.sleep(1.5)

    # 2. Start uvicorn webapp on 0.0.0.0:8090 (accessible from mobile & other devices on LAN)
    if not is_port_open("127.0.0.1", 8090):
        subprocess.Popen(
            [str(UVICORN_EXE), "app:app", "--host", "0.0.0.0", "--port", "8090"],
            cwd=str(BASE_DIR),
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        time.sleep(1.5)

    # 3. Watch for camera coming online -> auto-update IP & open portal
    was_online = False
    if "--open-now" in sys.argv:
        webbrowser.open(PORTAL_URL)

    while True:
        ip = discover_camera_ip()
        is_online = ip is not None
        if is_online:
            update_ip_if_changed(ip)
            if not was_online:
                webbrowser.open(PORTAL_URL)
        was_online = is_online
        time.sleep(5)


if __name__ == "__main__":
    main()
