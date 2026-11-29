# Production Deployment & Operations Guide

This guide details the procedures for deploying, hardening, and maintaining the ChessLab platform in a production Linux or containerized environment.

---

## 1. System Requirements

- **Operating System:** Ubuntu 22.04 LTS / Debian 12 / RHEL 9
- **Python:** 3.10+ (tested through Python 3.14)
- **Node.js:** 18.x or 20.x LTS (for Tailwind CSS asset compilation)
- **Stockfish:** Version 16+ (`apt install stockfish` or compile from official source)
- **Memory:** Minimum 1GB RAM (recommended: 2GB+ to support Stockfish transposition hash tables)
- **Reverse Proxy:** Nginx or Caddy with SSL/TLS termination

---

## 2. Environment Variables (.env)

Create a secure `.env` file in the project root:

```ini
# Flask Runtime
FLASK_APP=run.py
FLASK_CONFIG=production
SECRET_KEY=generate-a-secure-64-character-hex-key-here

# Database
# SQLite (Standard single-instance):
DATABASE_URL=sqlite:///instance/chess.db
# PostgreSQL (High-concurrency):
# DATABASE_URL=postgresql://chess_user:strong_password@localhost:5432/chess_db

# Stockfish Configuration
# Debian/Ubuntu default package path:
STOCKFISH_PATH=/usr/games/stockfish
STOCKFISH_DEPTH=16
STOCKFISH_THREADS=2
STOCKFISH_HASH_MB=128
STOCKFISH_MULTIPV=3
STOCKFISH_MOVETIME_MS=800

# Rate Limiting Storage (Memory for single worker; Redis for multi-worker)
RATELIMIT_STORAGE_URI=memory://
# RATELIMIT_STORAGE_URI=redis://localhost:6379/0

# AI Commentary (Optional - Google Gemini)
GEMINI_API_KEY=your_gemini_api_key_here
AI_MODEL=gemini-2.0-flash
```

---

## 3. Production Hardening Checklist

| Component | Setting | Status |
|---|---|---|
| **Debug Mode** | `DEBUG = False` | Active in `ProductionConfig` |
| **Session Cookies** | `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SECURE = True`, `SESSION_COOKIE_SAMESITE = "Lax"` | Verified |
| **Remember-Me Cookie** | `REMEMBER_COOKIE_SECURE = True`, `REMEMBER_COOKIE_DURATION = 14 days` | Verified |
| **CSRF Protection** | `WTF_CSRF_ENABLED = True` with `X-CSRFToken` header validation | Verified |
| **SQL Injection** | Parameterized SQLAlchemy ORM queries (zero raw SQL execution) | Verified |
| **XSS Protection** | Jinja2 autoescaping + frontend `escapeHtml` sanitization | Verified |
| **Tenant Isolation** | Strict `user_id == current_user.id` verification on all game operations | Verified |
| **Engine Isolation** | Dedicated Stockfish process lifecycle with `atexit.register(shutdown)` | Verified |
| **Rate Limiting** | Flask-Limiter active on analysis endpoints (e.g. 60/hr on AI move coach) | Verified |

---

## 4. Gunicorn Application Server Configuration

Run with Gunicorn using threaded workers to preserve Stockfish process coordination:

```bash
gunicorn --workers 2 \
         --threads 4 \
         --bind 127.0.0.1:5000 \
         --timeout 60 \
         --access-logfile logs/gunicorn-access.log \
         --error-logfile logs/gunicorn-error.log \
         "run:app"
```

---

## 5. Systemd Service Definition (`/etc/systemd/system/chesslab.service`)

```ini
[Unit]
Description=ChessLab Flask Application
After=network.target

[Service]
User=www-data
Group=www-data
WorkingDirectory=/var/www/chess_analysis_app
Environment="PATH=/var/www/chess_analysis_app/venv/bin:/usr/games:/usr/bin"
EnvironmentFile=/var/www/chess_analysis_app/.env
ExecStart=/var/www/chess_analysis_app/venv/bin/gunicorn --workers 2 --threads 4 --bind 127.0.0.1:5000 "run:app"
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

---

## 6. Nginx Reverse Proxy Configuration

```nginx
server {
    listen 80;
    server_name chess.yourdomain.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name chess.yourdomain.com;

    ssl_certificate /etc/letsencrypt/live/chess.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/chess.yourdomain.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;

    # Static assets caching
    location /static/ {
        alias /var/www/chess_analysis_app/app/static/;
        expires 30d;
        add_header Cache-Control "public, no-transform";
    }

    # Proxy to Gunicorn
    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 60s;
        proxy_connect_timeout 10s;
    }
}
```

---

## 7. Database Migrations

Apply any pending database migrations before launching:

```bash
flask db upgrade
```

