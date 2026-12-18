import asyncio
import json
import socket
import struct
import time
from pathlib import Path
from typing import Any, Optional

import httpx
import websockets
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
STATIC_DIR = BASE_DIR / "static"
RECORDINGS_DIR = BASE_DIR / "recordings"
RECORDINGS_DIR.mkdir(exist_ok=True)
SNAPSHOTS_DIR = BASE_DIR / "snapshots"
SNAPSHOTS_DIR.mkdir(exist_ok=True)

record_state: dict[str, Any] = {
    "active": False,
    "file": None,
    "bytes": 0,
    "task": None,
}

DEFAULT_CONFIG = {
    "ip": "192.168.0.101",
    "did": 452362411,
    "mac": "60:7E:A4:61:2D:3F",
    "model": "chuangmi.camera.ipc019",
    "stream_name": "deepak_cam",
    "go2rtc_url": "http://127.0.0.1:1984",
    "rtsp_port": 8554,
    "token": "",
    "gemini_api_key": "",
}

VERIFIED_PROPS = [
    "power",
    "light",
    "night_mode",
    "motion_record",
    "flip",
    "wdr",
    "watermark",
    "sdcard_status",
    "track",
    "full_color",
    "improve_program",
    "max_client",
    "mini_level",
]

SETTER_MAP = {
    "power": "set_power",
