#!/usr/bin/env bash
# Деплой klodmit-ai-bot на сервер: синк кода + docker build + restart
#
# Использование:
#   ./deploy.sh                 # на 185.203.4.112
#   SERVER=user@host ./deploy.sh
#
set -euo pipefail

SERVER="${SERVER:-root@185.203.4.112}"
DIR="${DIR:-/opt/klodmit-ai-bot}"
NAME="klodmit-ai-bot"

echo "→ sync $SERVER:$DIR"
ssh "$SERVER" "mkdir -p $DIR $DIR/data"
rsync -az --delete \
  --exclude '.git' --exclude 'data' --exclude '.env' \
  --exclude '__pycache__' --exclude '.venv' --exclude 'venv' \
  ./ "$SERVER:$DIR/"

echo "→ build"
ssh "$SERVER" "cd $DIR && docker build -t $NAME:latest ."

echo "→ restart"
ssh "$SERVER" "docker rm -f $NAME 2>/dev/null || true; \
  docker run -d --name $NAME --restart unless-stopped \
    --env-file $DIR/.env \
    -v $DIR/data:/app/data \
    -v $DIR/persona.md:/app/persona.md:ro \
    $NAME:latest"

echo "→ logs"
sleep 5
ssh "$SERVER" "docker logs $NAME --tail 15"
