# Deployment

The app runs on one Ubuntu 24.04 server (AWS EC2, t3.xlarge, 40 GB disk, fixed address) behind nginx:
<https://species-invader.besser-pearl.org> (Cloudflare proxy, DNS record `species-invader` on `besser-pearl.org`).

- `/`, `/introduce`, `/explore`, `/notebook`, `/about`: the built React frontend
- everything else: the FastAPI backend (`explorer.app:app`, port 8000)
- `/agent-ws`: the assistant's WebSocket (port 8765)

## Deploy from a working copy

The database and the built frontend are not in git, so they are copied from your machine.

```bash
HOST=species-invader.besser-pearl.org
SERVER=ubuntu@<server address>

# 1. Build the frontend for the public address
(cd out/app/frontend && VITE_API_URL=https://$HOST VITE_AGENT_URL=wss://$HOST/agent-ws \
   npx vite build --outDir "$PWD/../../../deploy/frontend-build" --emptyOutDir)
# two iframe addresses are hard-coded by app/build_app.py
LC_ALL=C find deploy/frontend-build -type f \( -name '*.js' -o -name '*.html' \) \
   -exec sed -i '' -e "s#http://localhost:8000#https://$HOST#g" -e "s#ws://localhost:8765#wss://$HOST/agent-ws#g" {} +

# 2. Copy code, generated app, database and the OpenAI key file
rsync -az --exclude __pycache__ explorer app traits patches deploy $SERVER:app/
rsync -az --exclude __pycache__ out/app/backend out/app/agents $SERVER:app/out/app/
scp .env $SERVER:app/.env          # one line: OPENAI_API_KEY=...

# 3. Install and (re)start everything
ssh $SERVER 'cd ~/app && bash deploy/setup.sh'
```

`setup.sh` is safe to run again after each copy. Services: `species-backend`, `species-agent`, `nginx`
(`sudo systemctl status ...`, `sudo journalctl -u species-agent -f`).

`requirements-*.txt` are the exact versions of the two local environments (`.venv` for the backend,
`.venv-agent` for the assistant, Python 3.11, with the BAF patch from `patches/`).

The site has no password: anyone with the link can use the assistant, which spends the OpenAI key.
