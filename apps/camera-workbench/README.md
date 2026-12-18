# Mi Cam Workbench (Dwirro Hardware Body)

Integrates Xiaomi `chuangmi.camera.ipc019` (`4.0.9_0426`) into Dwirro as a physical vision, PTZ, and two-way voice agent.

## Features
- Monochrome live WebRTC/MSE/RTSP portal (`static/index.html`)
- Local `miIO` UDP `54321` PTZ (`set_motor`) & 13 property toggles
- Bidirectional `PCMA/16000` audio + instant 0ms mic mute
- Free neural Voice Agent (`edge-tts` + `SpeechRecognition` + Pollinations/Gemini)
- On-demand `.mp4` recording & JPEG snapshots

## Setup
1. Copy `config.example.json` to `config.json` and set your 32-char `miIO` token.
2. Place `go2rtc_windows_amd64.exe` and `ffmpeg.exe` in `bin/`.
3. Copy `bin/go2rtc.example.yaml` to `bin/go2rtc.yaml` and link your Xiaomi account.
4. Run `Start_MiCam_Workbench.bat` or `Start_Public_Tunnel.bat`.

## Dwirro Integration
Use `CameraWorkbenchClient` from `@aip/tools` (`packages/tools/src/camera`) to connect Dwirro's AI core to the physical camera.
