#!/usr/bin/env bash
# Sets up Species Invader on a fresh Ubuntu 24.04 server.
# Expects the repository files in ~/app (see deploy/README.md) and runs as the "ubuntu" user.
set -euo pipefail
APP=/home/ubuntu/app
cd "$APP"

sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq nginx apache2-utils patch >/dev/null

# Python environments (uv downloads the right Python versions itself)
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

[ -d .venv ] || uv venv --python 3.12 .venv
uv pip install -q --python .venv/bin/python -r deploy/requirements-backend.txt

[ -d .venv-agent ] || uv venv --python 3.11 .venv-agent
# CPU-only torch: the default Linux wheel pulls several GB of GPU libraries
uv pip install -q --python .venv-agent/bin/python torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
uv pip install -q --python .venv-agent/bin/python -r deploy/requirements-agent.txt

# BAF patch for the OpenAI Responses API (see patches/README.md)
SITE=.venv-agent/lib/python3.11/site-packages
if (cd "$SITE" && patch -p1 --dry-run -s < "$APP/patches/baf-4.6.1-openai-responses-api.patch" >/dev/null 2>&1); then
  (cd "$SITE" && patch -p1 -s < "$APP/patches/baf-4.6.1-openai-responses-api.patch")
  echo "BAF patch applied"
else
  echo "BAF patch not applied (already applied, or it does not fit)"
fi

# Services
sudo tee /etc/systemd/system/species-backend.service >/dev/null <<EOF
[Unit]
Description=Species Invader backend
After=network.target
[Service]
User=ubuntu
WorkingDirectory=$APP
Environment=BACKEND_DIR=out/app/backend
ExecStart=$APP/.venv/bin/python -m uvicorn explorer.app:app --host 127.0.0.1 --port 8000
Restart=always
[Install]
WantedBy=multi-user.target
EOF

sudo tee /etc/systemd/system/species-agent.service >/dev/null <<EOF
[Unit]
Description=Species Invader assistant
After=network.target species-backend.service
[Service]
User=ubuntu
WorkingDirectory=$APP
ExecStart=$APP/.venv-agent/bin/python app/run_agent.py
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF


# Self-signed certificate: Cloudflare (SSL mode "Full") connects to the server over HTTPS
[ -f /etc/nginx/species-invader.crt ] || sudo openssl req -x509 -nodes -newkey rsa:2048 -days 365 -subj "/CN=species-invader" \
  -keyout /etc/nginx/species-invader.key -out /etc/nginx/species-invader.crt 2>/dev/null

# Web server: built frontend, everything else goes to the backend, /agent-ws to the assistant
sudo rm -rf /var/www/species-invader
sudo cp -r "$APP/deploy/frontend-build" /var/www/species-invader
sudo tee /etc/nginx/sites-available/species-invader >/dev/null <<'EOF'
map $http_upgrade $connection_upgrade { default upgrade; '' close; }
server {
    listen 80 default_server;
    listen 443 ssl default_server;
    ssl_certificate /etc/nginx/species-invader.crt;
    ssl_certificate_key /etc/nginx/species-invader.key;
    server_name _;
    root /var/www/species-invader;
    gzip on;
    gzip_types text/css application/javascript application/json image/svg+xml;

    location = /          { try_files /index.html =404; }
    location = /introduce { try_files /index.html =404; }
    location = /explore   { try_files /index.html =404; }
    location = /notebook  { try_files /index.html =404; }
    location = /about     { try_files /index.html =404; }
    # the screens' former addresses
    location = /map       { return 301 /explore; }
    # The generated list endpoints return a whole table whatever "limit" says: with five million records
    # one request would tie the server up, and nothing in the app calls them.
    location ~ ^/(occurrence|event|location|multimedia|taxon)/?$ { return 403 "This list is too large to serve whole. Use the app or /explorer/api/.\n"; }
    location = /overview  { return 301 /notebook; }

    location /agent-ws {
        proxy_pass http://127.0.0.1:8765/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_read_timeout 3600s;
    }
    # The pages' own scripts change with every deployment: Cloudflare must ask again instead of keeping them 4 hours.
    location ~ ^/explorer/[^/]+\.js$ {
        add_header Cache-Control "no-cache" always;
        proxy_hide_header Cache-Control;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
    }
    location / { try_files $uri @backend; }
    location @backend {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_read_timeout 120s;
    }
}
EOF
sudo ln -sf /etc/nginx/sites-available/species-invader /etc/nginx/sites-enabled/species-invader
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl daemon-reload
sudo systemctl enable -q species-backend species-agent
sudo systemctl restart species-backend species-agent nginx
echo "setup done"
