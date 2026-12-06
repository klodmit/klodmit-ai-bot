#!/usr/bin/env bash
# Деплой klodmit-ai-bot на сервер: синк кода + docker compose up
set -euo pipefail

SERVER="${SERVER:-root@135.106.192.230}"
DIR="${DIR:-/opt/klodmit-ai-bot}"

echo "→ sync $SERVER:$DIR"
ssh "$SERVER" "mkdir -p $DIR"
rsync -az --delete \
  --exclude '.git' --exclude 'data' --exclude '.env' --exclude '__pycache__' \
  --exclude '.venv' --exclude 'venv' \
  ./ "$SERVER:$DIR/"

echo "→ build & restart"
ssh "$SERVER" "cd $DIR && docker compose up -d --build"

echo "→ logs"
ssh "$SERVER" "cd $DIR && docker compose logs --tail 20"
