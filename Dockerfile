FROM python:3.12-slim

# базовые утилиты для отладки (минимум)
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot/ bot/
COPY persona.md .

# Непривилегированный пользователь (uid 1000)
RUN groupadd -g 1000 bot && useradd -u 1000 -g 1000 -m -d /app bot \
    && chown -R 1000:1000 /app
# Гигиена: убираем инструменты побега из контейнера (на случай, если
# когда-нибудь появятся capabilities)
RUN rm -f /usr/bin/nsenter /usr/sbin/nsenter \
          /usr/bin/unshare /usr/sbin/unshare \
          /usr/bin/newuidmap /usr/bin/newgidmap \
          /usr/bin/newgrp /usr/bin/chsh 2>/dev/null || true
USER 1000

ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "bot.main"]
