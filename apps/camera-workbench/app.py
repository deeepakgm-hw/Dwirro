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
    "light": "set_light",
    "night_mode": "set_night_mode",
    "motion_record": "set_motion_record",
    "flip": "set_flip",
    "wdr": "set_wdr",
    "watermark": "set_watermark",
    "track": "set_track",
    "full_color": "set_full_color",
}


def load_config() -> dict[str, Any]:
    if CONFIG_PATH.exists():
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return {**DEFAULT_CONFIG, **data}
    CONFIG_PATH.write_text(json.dumps(DEFAULT_CONFIG, indent=2), encoding="utf-8")
    return dict(DEFAULT_CONFIG)


def save_config(cfg: dict[str, Any]) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def miio_hello(ip: str, timeout: float = 1.5) -> dict[str, Any]:
    hello = bytes.fromhex("21310020" + "f" * 56)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    t0 = time.perf_counter()
    try:
        sock.sendto(hello, (ip, 54321))
        data, _ = sock.recvfrom(1024)
        rtt_ms = round((time.perf_counter() - t0) * 1000, 2)
        if len(data) >= 32 and data[:2] == b"\x21\x31":
            did = struct.unpack(">I", data[8:12])[0]
            stamp = struct.unpack(">I", data[12:16])[0]
            token_hex = data[16:32].hex()
            return {
                "online": True,
                "rtt_ms": rtt_ms,
                "did": did,
                "did_hex": f"0x{did:08x}",
                "uptime_s": stamp,
                "token_masked": token_hex == "f" * 32,
            }
        return {"online": False, "error": "Invalid miIO header"}
    except Exception as e:
        return {"online": False, "error": str(e)}
    finally:
        sock.close()


def get_miio_device():
    cfg = load_config()
    token = (cfg.get("token") or "").strip()
    if len(token) != 32:
        raise HTTPException(
            status_code=400,
            detail="32-char miIO device token is not configured yet. Set it in the Token panel.",
        )
    from miio import Device

    return Device(ip=cfg["ip"], token=token)


app = FastAPI(title="Mi Cam Reverse-Engineering Workbench")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class TokenPayload(BaseModel):
    token: str
    ip: Optional[str] = None


class MiioCommandPayload(BaseModel):
    method: str
    params: Any = []


class PtzPayload(BaseModel):
    direction: str


class PropSetPayload(BaseModel):
    key: str
    value: Any


class SpeakPayload(BaseModel):
    text: str
    voice: str = "en-US-AvaMultilingualNeural"


class AgentChatPayload(BaseModel):
    text: str
    voice: str = "en-US-AvaMultilingualNeural"


agent_history: list[dict[str, str]] = []


class RobotKeyPayload(BaseModel):
    gemini_api_key: str


class LookPayload(BaseModel):
    prompt: str = "Briefly describe what you see in 1 or 2 short sentences as a helpful home robot."
    speak: bool = True


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
async def api_status():
    cfg = load_config()
    probe = miio_hello(cfg["ip"])
    go2rtc_info = {"online": False, "streams": {}}
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            r = await client.get(f"{cfg['go2rtc_url']}/api/streams")
            if r.status_code == 200:
                go2rtc_info = {"online": True, "streams": r.json()}
    except Exception as e:
        go2rtc_info["error"] = str(e)

    return {
        "config": {
            "ip": cfg["ip"],
            "did": cfg["did"],
            "mac": cfg["mac"],
            "model": cfg["model"],
            "stream_name": cfg["stream_name"],
            "go2rtc_url": cfg["go2rtc_url"],
            "rtsp_url": f"rtsp://127.0.0.1:{cfg['rtsp_port']}/{cfg['stream_name']}",
            "has_token": len((cfg.get("token") or "").strip()) == 32,
        },
        "miio_probe": probe,
        "go2rtc": go2rtc_info,
    }


@app.get("/api/probe/ports")
def api_probe_ports():
    cfg = load_config()
    ports = [21, 22, 23, 80, 443, 554, 1935, 5000, 8000, 8080, 8443, 8554, 54321]
    results = []
    for p in ports:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.4)
        try:
            is_open = s.connect_ex((cfg["ip"], p)) == 0
            results.append({"port": p, "open": is_open})
        except Exception:
            results.append({"port": p, "open": False})
        finally:
            s.close()
    return {"ip": cfg["ip"], "ports": results}


@app.get("/api/probe/rtsp")
def api_probe_rtsp():
    cfg = load_config()
    rtsp_url = f"rtsp://127.0.0.1:{cfg['rtsp_port']}/{cfg['stream_name']}"
    try:
        s = socket.create_connection(("127.0.0.1", cfg["rtsp_port"]), timeout=6.0)
        req = (
            f"DESCRIBE {rtsp_url} RTSP/1.0\r\n"
            f"CSeq: 1\r\n"
            f"Accept: application/sdp\r\n\r\n"
        ).encode()
        s.sendall(req)
        resp = s.recv(4096).decode(errors="replace")
        s.close()
        return {"ok": "200 OK" in resp, "rtsp_url": rtsp_url, "sdp_raw": resp}
    except Exception as e:
        return {"ok": False, "rtsp_url": rtsp_url, "error": str(e)}


@app.post("/api/token")
def api_save_token(payload: TokenPayload):
    token = payload.token.strip()
    if len(token) != 32 or not all(c in "0123456789abcdefABCDEF" for c in token):
        raise HTTPException(status_code=400, detail="Token must be a 32-character hex string.")
    cfg = load_config()
    cfg["token"] = token.lower()
    if payload.ip:
        cfg["ip"] = payload.ip.strip()
    save_config(cfg)
    return {"saved": True, "ip": cfg["ip"]}


@app.get("/api/miio/info")
def api_miio_info():
    dev = get_miio_device()
    try:
        info = dev.info()
        return {"ok": True, "info": info.raw}
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/miio/props")
def api_miio_props():
    dev = get_miio_device()
    try:
        vals = dev.raw_command("get_prop", VERIFIED_PROPS)
        props = dict(zip(VERIFIED_PROPS, vals))
        nas = None
        try:
            nas = dev.raw_command("nas_get_config", [])
        except Exception:
            pass
        return {"ok": True, "props": props, "nas": nas}
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/api/miio/prop")
def api_miio_set_prop(payload: PropSetPayload):
    if payload.key not in SETTER_MAP:
        raise HTTPException(status_code=400, detail=f"Unsupported property: {payload.key}")
    dev = get_miio_device()
    method = SETTER_MAP[payload.key]
    try:
        res = dev.raw_command(method, [payload.value])
        return {"ok": True, "method": method, "value": payload.value, "result": res}
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/api/miio/command")
def api_miio_command(payload: MiioCommandPayload):
    dev = get_miio_device()
    try:
        res = dev.raw_command(payload.method, payload.params)
        return {"ok": True, "method": payload.method, "result": res}
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/api/miio/ptz")
def api_miio_ptz(payload: PtzPayload):
    dev = get_miio_device()
    dir_map = {"stop": 0, "left": 1, "right": 2, "up": 3, "down": 4}
    if payload.direction not in dir_map:
        raise HTTPException(status_code=400, detail=f"Unsupported direction: {payload.direction}")
    code = dir_map[payload.direction]
    try:
        res = dev.raw_command("set_motor", {"operation": code})
        return {"ok": True, "method": "set_motor", "operation": code, "result": res}
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


async def _record_worker(out_path: Path):
    cfg = load_config()
    url = f"{cfg['go2rtc_url']}/api/stream.mp4?src={cfg['stream_name']}"
    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream("GET", url) as resp:
                with out_path.open("wb") as f:
                    async for chunk in resp.aiter_bytes(chunk_size=65536):
                        if not record_state["active"]:
                            break
                        f.write(chunk)
                        record_state["bytes"] += len(chunk)
    except asyncio.CancelledError:
        pass
    finally:
        record_state["active"] = False


@app.get("/api/record/status")
def api_record_status():
    return {
        "active": record_state["active"],
        "file": record_state["file"],
        "bytes": record_state["bytes"],
    }


@app.post("/api/record/start")
async def api_record_start():
    if record_state["active"]:
        return {"ok": True, "already_recording": True, "file": record_state["file"]}
    ts = time.strftime("%Y%m%d_%H%M%S")
    out_path = RECORDINGS_DIR / f"deepak_cam_{ts}.mp4"
    record_state["active"] = True
    record_state["file"] = str(out_path)
    record_state["bytes"] = 0
    record_state["task"] = asyncio.create_task(_record_worker(out_path))
    return {"ok": True, "active": True, "file": str(out_path)}


@app.post("/api/record/stop")
async def api_record_stop():
    record_state["active"] = False
    t = record_state.get("task")
    if t and not t.done():
        t.cancel()
        try:
            await t
        except asyncio.CancelledError:
            pass
    return {"ok": True, "active": False, "file": record_state["file"], "bytes": record_state["bytes"]}


@app.get("/api/audio/tts.mp3")
def api_audio_tts_mp3():
    mp3_path = BASE_DIR / "tts_out.mp3"
    if not mp3_path.exists():
        raise HTTPException(status_code=404, detail="No TTS audio generated yet.")
    return FileResponse(mp3_path, media_type="audio/mpeg")


@app.get("/api/audio/tts.wav")
def api_audio_tts_wav():
    wav_path = BASE_DIR / "tts_out.wav"
    if not wav_path.exists():
        raise HTTPException(status_code=404, detail="No TTS audio generated yet.")
    return FileResponse(wav_path, media_type="audio/wav")


@app.post("/api/audio/speak")
async def api_audio_speak(payload: SpeakPayload):
    text = (payload.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text cannot be empty.")
    cfg = load_config()
    voice = (payload.voice or "en-IN-NeerjaNeural").strip()
    mp3_path = BASE_DIR / "tts_out.mp3"
    src = None
    audio_bytes = 0

    # Try free Microsoft Edge Neural Voice first
    try:
        import edge_tts

        comm = edge_tts.Communicate(text, voice)
        await comm.save(str(mp3_path))
        if mp3_path.exists() and mp3_path.stat().st_size > 100:
            src = "ffmpeg:http://127.0.0.1:8090/api/audio/tts.mp3#input=file#audio=pcma/16000"
            audio_bytes = mp3_path.stat().st_size
    except Exception:
        src = None

    # Fallback to offline Windows SAPI if edge-tts is unavailable
    if not src:
        wav_path = BASE_DIR / "tts_out.wav"
        ps_cmd = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.SetOutputToWaveFile('{str(wav_path)}'); "
            "$s.Speak([Console]::In.ReadToEnd()); "
            "$s.Dispose()"
        )
        proc = await asyncio.create_subprocess_exec(
            "powershell", "-NoProfile", "-Command", ps_cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate(input=text.encode("utf-8"))
        if proc.returncode != 0 or not wav_path.exists():
            raise HTTPException(status_code=500, detail=f"TTS failed: {stderr.decode(errors='replace')}")
        src = "ffmpeg:http://127.0.0.1:8090/api/audio/tts.wav#input=file#audio=pcma/16000"
        audio_bytes = wav_path.stat().st_size

    async with httpx.AsyncClient(timeout=25.0) as client:
        r = await client.post(
            f"{cfg['go2rtc_url']}/api/streams",
            params={"dst": cfg["stream_name"], "src": src},
        )
    if r.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"go2rtc audio push failed: {r.text}")
    return {"ok": True, "spoken": text, "voice": voice, "bytes": audio_bytes}


@app.post("/api/agent/chat")
async def api_agent_chat(payload: AgentChatPayload):
    text = (payload.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")
    low = text.lower()
    reply = None
    action = None

    # Local robot action intents
    if any(k in low for k in ["turn left", "look left", "pan left"]):
        api_miio_ptz(PtzPayload(direction="left"))
        await asyncio.sleep(0.5)
        api_miio_ptz(PtzPayload(direction="stop"))
        action = "ptz:left"
        reply = "Sure, panning left now."
    elif any(k in low for k in ["turn right", "look right", "pan right"]):
        api_miio_ptz(PtzPayload(direction="right"))
        await asyncio.sleep(0.5)
        api_miio_ptz(PtzPayload(direction="stop"))
        action = "ptz:right"
        reply = "Panning right for you."
    elif any(k in low for k in ["look up", "tilt up"]):
        api_miio_ptz(PtzPayload(direction="up"))
        await asyncio.sleep(0.4)
        api_miio_ptz(PtzPayload(direction="stop"))
        action = "ptz:up"
        reply = "Tilting up."
    elif any(k in low for k in ["look down", "tilt down"]):
        api_miio_ptz(PtzPayload(direction="down"))
        await asyncio.sleep(0.4)
        api_miio_ptz(PtzPayload(direction="stop"))
        action = "ptz:down"
        reply = "Tilting down."
    elif "patrol" in low or "sweep" in low:
        await api_robot_patrol()
        action = "patrol"
        reply = "All done! I just finished a patrol sweep around the room."
    elif "sleep" in low or "power off" in low:
        api_miio_set_prop(PropSetPayload(key="power", value="off"))
        action = "power:off"
        reply = "Going into sleep mode. Just say wake up whenever you need me."
    elif "wake" in low or "power on" in low:
        api_miio_set_prop(PropSetPayload(key="power", value="on"))
        action = "power:on"
        reply = "I'm awake and ready! How can I help?"
    elif "night mode on" in low or "night vision on" in low:
        api_miio_set_prop(PropSetPayload(key="night_mode", value=2))
        action = "night_mode:2"
        reply = "Night vision is now on."
    elif "night mode off" in low or "night vision off" in low:
        api_miio_set_prop(PropSetPayload(key="night_mode", value=1))
        action = "night_mode:1"
        reply = "Night vision is turned off."
    elif "light off" in low or "led off" in low:
        api_miio_set_prop(PropSetPayload(key="light", value="off"))
        action = "light:off"
        reply = "Got it, status light is off."
    elif "light on" in low or "led on" in low:
        api_miio_set_prop(PropSetPayload(key="light", value="on"))
        action = "light:on"
        reply = "Status light is back on."

    # Conversational AI: Gemini Vision (if key + visual question) or free Pollinations GPT voice assistant
    if reply is None:
        cfg = load_config()
        gemini_key = (cfg.get("gemini_api_key") or "").strip()
        is_visual = any(k in low for k in ["see", "look", "room", "camera", "front", "photo", "who is"])
        if gemini_key and is_visual:
            res = await api_robot_look(LookPayload(prompt=f"Reply warmly and concisely in 1-2 short spoken sentences like a friendly voice assistant: {text}", speak=False))
            reply = res["description"]
            action = "gemini_vision"
        else:
            agent_history.append({"role": "user", "content": text})
            messages = [
                {
                    "role": "system",
                    "content": (
                        "You are Deepak's friendly, warm, intelligent smart-camera voice assistant "
                        "(like ChatGPT Voice / Google Assistant). Keep every reply natural, conversational, "
                        "and brief (1-3 short sentences, plain spoken text with no markdown or emojis) "
                        "because it will be spoken aloud on the camera's speaker. You can also pan/tilt, "
                        "patrol, toggle night vision, light, or sleep when asked."
                    ),
                },
                *agent_history[-6:],
            ]
            try:
                from urllib.parse import quote
                sys_prompt = (
                    "You are Deepak's friendly, warm smart-camera voice assistant "
                    "(like ChatGPT Voice / Google Assistant). Reply naturally in 1-2 short spoken sentences "
                    "with plain text (no markdown or emojis)."
                )
                async with httpx.AsyncClient(timeout=12.0) as client:
                    pr = await client.get(
                        f"https://text.pollinations.ai/{quote(text)}",
                        params={"system": sys_prompt},
                    )
                if pr.status_code == 200 and pr.text.strip():
                    reply = pr.text.strip()
                    agent_history.append({"role": "assistant", "content": reply})
                    action = "gpt_voice"
            except Exception:
                reply = None

            if not reply:
                action = "local_fallback"
                reply = f"I'm here and ready! You can ask me to look around, patrol, or chat anytime."

    await api_audio_speak(SpeakPayload(text=reply, voice=payload.voice))
    return {"ok": True, "action": action, "reply": reply, "voice": payload.voice}


@app.post("/api/robot/key")
def api_robot_save_key(payload: RobotKeyPayload):
    cfg = load_config()
    cfg["gemini_api_key"] = payload.gemini_api_key.strip()
    save_config(cfg)
    return {"saved": True, "has_key": bool(cfg["gemini_api_key"])}


@app.get("/api/robot/snapshot")
async def api_robot_snapshot():
    cfg = load_config()
    url = f"{cfg['go2rtc_url']}/api/frame.jpeg?src={cfg['stream_name']}"
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(url)
    if r.status_code != 200 or len(r.content) < 500:
        raise HTTPException(status_code=502, detail=f"Failed to capture JPEG frame (status={r.status_code}, bytes={len(r.content)})")
    out = SNAPSHOTS_DIR / "latest.jpg"
    out.write_bytes(r.content)
    return Response(content=r.content, media_type="image/jpeg")


@app.post("/api/robot/patrol")
async def api_robot_patrol():
    dev = get_miio_device()
    steps_seq = [
        ("left", 1, 0.8),
        ("stop", 0, 0.6),
        ("right", 2, 1.6),
        ("stop", 0, 0.6),
        ("left", 1, 0.8),
        ("stop", 0, 0.2),
    ]
    log = []
    for name, op, delay in steps_seq:
        dev.raw_command("set_motor", {"operation": op})
        log.append(name)
        await asyncio.sleep(delay)
    return {"ok": True, "sequence": log}


@app.post("/api/robot/look")
async def api_robot_look(payload: LookPayload):
    import base64

    cfg = load_config()
    api_key = (cfg.get("gemini_api_key") or "").strip()
    if not api_key:
        raise HTTPException(status_code=400, detail="Gemini API key not set. Save it in the Robot Agent panel first.")

    # 1. Capture live frame
    url = f"{cfg['go2rtc_url']}/api/frame.jpeg?src={cfg['stream_name']}"
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(url)
    if r.status_code != 200 or len(r.content) < 500:
        raise HTTPException(status_code=502, detail="Failed to capture frame from camera.")
    (SNAPSHOTS_DIR / "latest.jpg").write_bytes(r.content)
    b64_img = base64.b64encode(r.content).decode("ascii")

    # 2. Ask Gemini Vision
    gemini_url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    body = {
        "contents": [{
            "parts": [
                {"text": payload.prompt},
                {"inline_data": {"mime_type": "image/jpeg", "data": b64_img}},
            ]
        }]
    }
    async with httpx.AsyncClient(timeout=25.0) as client:
        gr = await client.post(gemini_url, json=body)
    if gr.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Gemini API error: {gr.text}")
    data = gr.json()
    answer = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
        .strip()
    )
    if not answer:
        raise HTTPException(status_code=502, detail="Empty response from Gemini Vision.")

    # 3. Speak answer out of camera speaker
    if payload.speak:
        await api_audio_speak(SpeakPayload(text=answer))

    return {"ok": True, "description": answer, "spoken": payload.speak}


@app.websocket("/go2rtc/api/ws")
async def go2rtc_ws_proxy(websocket: WebSocket):
    await websocket.accept()
    cfg = load_config()
    qs = websocket.url.query
    ws_base = cfg["go2rtc_url"].replace("http://", "ws://").replace("https://", "wss://")
    target = f"{ws_base}/api/ws" + (f"?{qs}" if qs else "")
    try:
        async with websockets.connect(target) as upstream:
            async def client_to_up():
                try:
                    while True:
                        msg = await websocket.receive()
                        if msg.get("type") == "websocket.disconnect":
                            break
                        if "text" in msg and msg["text"] is not None:
                            await upstream.send(msg["text"])
                        elif "bytes" in msg and msg["bytes"] is not None:
                            await upstream.send(msg["bytes"])
                except WebSocketDisconnect:
                    pass

            async def up_to_client():
                try:
                    async for data in upstream:
                        if isinstance(data, bytes):
                            await websocket.send_bytes(data)
                        else:
                            await websocket.send_text(data)
                except Exception:
                    pass

            await asyncio.gather(client_to_up(), up_to_client(), return_exceptions=True)
    except Exception:
        pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass


@app.api_route("/go2rtc/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def go2rtc_http_proxy(path: str, request: Request):
    cfg = load_config()
    qs = request.url.query
    target = f"{cfg['go2rtc_url']}/{path}" + (f"?{qs}" if qs else "")
    body = await request.body()
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.request(
            request.method,
            target,
            content=body if body else None,
            headers={k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length")},
        )
    return Response(
        content=r.content,
        status_code=r.status_code,
        media_type=r.headers.get("content-type"),
    )
