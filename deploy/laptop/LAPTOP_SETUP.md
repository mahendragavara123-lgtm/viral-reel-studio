# Run the Viral Reel Studio engine on your own computer (free)

The website stays on Vercel. The engine (database, queue, AI planner, FFmpeg renderer, video files) runs on your
computer inside Docker. A free **Cloudflare quick tunnel** gives it a public `https://….trycloudflare.com` address, and a
small helper (`tunnel_sync.py`) points the website at that address automatically every time it changes.

```
Browser ──► Vercel website ──/api──► https://random-words.trycloudflare.com ──► your computer (Docker)
```

**What you need:** Windows 10/11, macOS or Linux · 8 GB RAM or more · about 10 GB free disk · a normal internet connection.
The site works **only while your computer is on, awake and online**.

---

## One-time setup

### 1. Install Docker Desktop
1. Download it from **docker.com/products/docker-desktop** (free for personal and education use).
2. Install it and restart if asked. Windows: if it asks to install or update **WSL 2**, say yes.
3. Open Docker Desktop and wait until it says **Engine running** (bottom-left).
4. Optional: *Settings → Resources* → give Docker at least **4 GB memory**.

### 2. Download the code
- Easiest: open **github.com/mahendragavara123-lgtm/viral-reel-studio** → green **Code** button → **Download ZIP** →
  unzip it, for example into `Documents`. The folder is called `viral-reel-studio-main`.
- Or with Git: `git clone https://github.com/mahendragavara123-lgtm/viral-reel-studio.git`

### 3. Create a Vercel token (lets the helper update the website)
1. Go to **vercel.com/account/tokens** → **Create Token**.
2. Name it `laptop-engine`, set the scope to your team, and choose a long or no expiration → **Create**.
3. Copy the token. You'll paste it into a file on your computer in the next step, never in a chat.

### 4. Create the settings file
1. Open the folder `viral-reel-studio-main/deploy/laptop`.
2. Make a copy of `.env.example` and name the copy exactly `.env`.
   - Windows: in File Explorer turn on *View → Show → File name extensions*, so it doesn't become `.env.txt`.
3. Open `.env` with Notepad (or TextEdit) and paste your token after `VERCEL_TOKEN=` (no spaces, no quotes). Save.
4. Optional: put a Claude API key after `ANTHROPIC_API_KEY=` for AI-written edit plans. Without it the built-in
   rule-based planner is used.

### 5. Start it
Open a terminal **in the `deploy/laptop` folder**:
- Windows: open the folder in File Explorer, click the address bar, type `powershell`, press Enter.
- macOS: right-click the folder → *New Terminal at Folder*.

Run:

```bash
docker compose up -d --build
```

The first build downloads and builds everything (FFmpeg, headless Chrome, the speech model). It takes **10–30 minutes**.
Later starts take seconds.

### 6. Watch it connect
```bash
docker compose logs -f sync
```
Within a few minutes you should see:
```
Tunnel address: https://some-random-words.trycloudflare.com
Vercel: BACKEND_URL set, redeploying website (...)
Vercel: website redeployed and live
READY: open https://viral-reel-studio-rho.vercel.app (engine at https://...)
```
Press `Ctrl+C` to stop watching (the engine keeps running). Open the website and sign up.

---

## Every day

| I want to… | Command (in `deploy/laptop`) |
|---|---|
| Start the engine | `docker compose up -d` — the tunnel gets a new address, and the website is updated automatically (about 1–2 min) |
| Stop the engine | `docker compose down` (your accounts, projects and videos are kept) |
| See if it's healthy | `docker compose ps` — everything should be *running* / *healthy* |
| Read the logs | `docker compose logs -f api worker sync` |
| Update after new code | download the code again (or `git pull`), then `docker compose up -d --build` |
| Delete EVERYTHING (all users, videos) | `docker compose down -v` |

Keep the computer from sleeping while people use the site (Windows: *Settings → System → Power → Sleep: Never* when plugged in).

## Limits of this free setup (honest list)
- The site is offline whenever your computer is off, asleep or disconnected. The website then shows
  "Can't reach the Viral Reel Studio server right now".
- Uploads are limited to **95 MB per video**, because Cloudflare's free tunnel accepts at most 100 MB per request.
- Quick tunnels are Cloudflare's free testing tier, with no uptime guarantee. For a permanent address, a Cloudflare
  *named* tunnel needs a domain you own (about $10/year).
- Each start redeploys the Vercel website once. That's free, but it takes 1–2 minutes before the site works.

## Troubleshooting
| Symptom | Fix |
|---|---|
| `docker: command not found` / cannot connect to Docker | Start Docker Desktop and wait for *Engine running* |
| sync log: `VERCEL_TOKEN … not set` | `.env` is missing, misnamed (`.env.txt`) or the token line is empty. Fix it, then `docker compose up -d` |
| sync log: `could not set BACKEND_URL (HTTP 403)` | The token has no access to the team that owns the project. Create it with the right scope |
| sync log keeps saying `waiting for the tunnel address to answer` | Check `docker compose logs tunnel` and `docker compose ps` (the api must be *healthy*) |
| Render fails with "out of memory" / killed | Give Docker more memory (step 1.4) |

## Security
- Only the API is reachable from the internet, through the tunnel. The database and queue are not exposed, and port
  8000 is bound to this computer only.
- A random secret key is generated on first start and kept in a Docker volume. Your `.env` stays on your computer
  and is ignored by Git.
