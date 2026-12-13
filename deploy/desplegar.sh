#!/bin/sh
# Construye la imagen y levanta el contenedor (solo accesible desde 127.0.0.1:8030; nginx publica HTTPS)
set -e
cd "$(dirname "$0")/.."
docker build -q -t grupoe-app .
docker rm -f grupoe-app 2>/dev/null || true
docker run -d --name grupoe-app --restart unless-stopped --env-file .env \
  --memory 384m --memory-swap 512m --cpus 0.7 --pids-limit 200 --read-only --tmpfs /tmp \
  --cap-drop ALL --security-opt no-new-privileges -p 127.0.0.1:8030:8000 grupoe-app
