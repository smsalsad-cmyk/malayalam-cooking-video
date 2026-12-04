#!/bin/sh
# Starts the video server on this Mac/Linux computer so the phone app can use it over Wi-Fi.
cd "$(dirname "$0")"
[ -f .venv/bin/activate ] && . .venv/bin/activate
IP=$( (ipconfig getifaddr en0 2>/dev/null) || hostname -I 2>/dev/null | awk '{print $1}')
echo
echo "Type this in the phone app:  http://${IP}:8000"
echo
exec python -m uvicorn server:app --host 0.0.0.0 --port 8000
