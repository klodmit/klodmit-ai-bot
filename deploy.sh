#!/usr/bin/env bash
# Деплой klodmit-ai-bot на 185.203.4.112 (加固: read-only fs, non-root, cap_drop ALL)
#
#   ./deploy.sh                    # на сервер по ssh
#   SERVER=user@host ./deploy.sh
#
set -euo pipefail

SERVER="${SERVER:-root@185.203.4.112}"
DIR="${DIR:-/opt/klodmit-ai-bot}"
NAME="klodmit-ai-bot"

echo "→ sync code to $SERVER:$DIR"
ssh "$SERVER" "mkdir -p $DIR/data"
# tar через ssh (rsync может отсутствовать)
tar -czf - \
  --exclude '.git' --exclude 'data' --exclude '.env' \
  --exclude '__pycache__' --exclude '.venv' --exclude 'venv' \
  --exclude '*.tar.gz' \
  -C "$(pwd)" . | ssh "$SERVER" "tar -xzf - -C $DIR"

echo "→ build image"
ssh "$SERVER" "cd $DIR && docker build -q -t $NAME:latest . 2>&1 | tail -3"

echo "→ run (加固-контейнер)"
ssh "$SERVER" "docker rm -f $NAME 2>/dev/null || true
docker run -d \
  --name $NAME \
  --restart unless-stopped \
  --read-only \
  --tmpfs /tmp \
  --user 1000:1000 \
  --security-opt no-new-privileges:true \
  --cap-drop ALL \
  --pids-limit 256 \
  --memory 512m \
  --cpus 1.0 \
  --env-file $DIR/.env \
  -v $DIR/data:/app/data \
  -v $DIR/persona.md:/app/persona.md:ro \
  --add-host api.telegram.org:149.154.167.220 \
  $NAME:latest"

echo "→ logs"
sleep 6
ssh "$SERVER" "docker logs $NAME --tail 12"
