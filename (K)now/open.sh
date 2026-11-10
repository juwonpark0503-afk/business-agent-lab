#!/usr/bin/env bash
# KNOW 서버를 (꺼져 있으면) 백그라운드로 켜고 브라우저를 연다.
cd "$(dirname "$0")"
URL="http://localhost:8000"

if ! curl -s "$URL/api/health" >/dev/null; then
  nohup .venv/bin/python run.py >/tmp/know-server.log 2>&1 &
  for _ in $(seq 1 20); do
    curl -s "$URL/api/health" >/dev/null && break
    sleep 0.5
  done
fi

# WSL이면 윈도우 브라우저, 아니면 xdg-open
if command -v explorer.exe >/dev/null; then explorer.exe "$URL"; else xdg-open "$URL"; fi
echo "열었습니다: $URL"
