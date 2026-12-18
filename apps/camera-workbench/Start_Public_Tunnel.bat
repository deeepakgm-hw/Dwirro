@echo off
cd /d "C:\Halfwave platforms\mi-cam-workbench"
echo Starting Mi Cam Workbench + Cloudflare HTTPS Tunnel (HTTP/2)...
start "" "C:\Halfwave platforms\mi-cam-workbench\.venv\Scripts\pythonw.exe" "C:\Halfwave platforms\mi-cam-workbench\launcher.py"
"C:\Halfwave platforms\mi-cam-workbench\bin\cloudflared.exe" tunnel --config "C:\Halfwave platforms\mi-cam-workbench\bin\cf_quick.yml" --protocol http2 --url http://127.0.0.1:8090
pause
