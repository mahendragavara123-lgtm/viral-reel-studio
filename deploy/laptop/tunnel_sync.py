"""Keeps the Vercel website pointed at this computer's Cloudflare quick tunnel.

A free quick tunnel gets a new random https://<words>.trycloudflare.com address every time it starts. This helper:
  1. reads the current address from cloudflared's metrics endpoint,
  2. writes it to /shared/public_url (the engine uses it for upload and media links),
  3. once the address answers, sets BACKEND_URL on the Vercel project and starts a production redeploy
     (only when the address changed since the last successful sync).
Standard library only. Never prints the token.
"""
import json
import os
import time
import urllib.error
import urllib.request

METRICS = os.environ.get("TUNNEL_METRICS", "http://tunnel:2000")
OUT = os.environ.get("PUBLIC_URL_FILE", "/shared/public_url")
STATE = os.environ.get("SYNC_STATE_FILE", "/shared/vercel_synced_url")
VERCEL_API = os.environ.get("VERCEL_API", "https://api.vercel.com")
TOKEN = os.environ.get("VERCEL_TOKEN", "").strip()
PROJECT = os.environ.get("VERCEL_PROJECT_ID", "").strip()
TEAM = os.environ.get("VERCEL_TEAM_ID", "").strip()
WEBSITE = os.environ.get("WEBSITE_URL", "").rstrip("/")


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def http(method: str, url: str, body: dict | None = None, token: str = "", timeout: float = 20) -> tuple[int, dict]:
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def read(path: str) -> str:
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def write(path: str, value: str) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(value)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def tunnel_url() -> str:
    try:
        _, d = http("GET", f"{METRICS}/quicktunnel", timeout=5)
    except (urllib.error.URLError, OSError, ValueError):
        return ""
    host = (d or {}).get("hostname") or ""
    return f"https://{host}" if host else ""


def reachable(url: str) -> bool:
    try:
        code, d = http("GET", f"{url}/api/health", timeout=10)
        return code == 200 and d.get("status") == "ok"
    except (urllib.error.URLError, OSError, ValueError):
        return False


def q(extra: str = "") -> str:
    parts = [p for p in (f"teamId={TEAM}" if TEAM else "", extra) if p]
    return ("?" + "&".join(parts)) if parts else ""


def sync_vercel(url: str) -> bool:
    code, d = http("POST", f"{VERCEL_API}/v10/projects/{PROJECT}/env{q('upsert=true')}", token=TOKEN,
                   body={"key": "BACKEND_URL", "value": url, "type": "plain", "target": ["production", "preview"]})
    if code not in (200, 201):
        log(f"Vercel: could not set BACKEND_URL (HTTP {code}: {d.get('error', {}).get('message', d)})")
        return False
    code, proj = http("GET", f"{VERCEL_API}/v9/projects/{PROJECT}{q()}", token=TOKEN)
    link = proj.get("link") or {}
    if code != 200 or link.get("type") != "github" or not link.get("repoId"):
        log(f"Vercel: project is not linked to GitHub (HTTP {code}); redeploy it once from the Vercel dashboard")
        return False
    code, dep = http("POST", f"{VERCEL_API}/v13/deployments{q('forceNew=1')}", token=TOKEN, body={
        "name": proj.get("name", "viral-reel-studio"), "project": PROJECT, "target": "production",
        "gitSource": {"type": "github", "repoId": link["repoId"], "ref": link.get("productionBranch") or "main"}})
    if code not in (200, 201):
        log(f"Vercel: redeploy failed (HTTP {code}: {dep.get('error', {}).get('message', dep)})")
        return False
    log(f"Vercel: BACKEND_URL set, redeploying website ({dep.get('id')})")
    for _ in range(60):  # wait up to ~10 min for the build
        time.sleep(10)
        code, st = http("GET", f"{VERCEL_API}/v13/deployments/{dep['id']}{q()}", token=TOKEN)
        state = st.get("readyState") or st.get("status")
        if state == "READY":
            log("Vercel: website redeployed and live")
            return True
        if state in ("ERROR", "CANCELED"):
            log(f"Vercel: redeploy {state}")
            return False
    log("Vercel: redeploy still building after 10 min; will check again")
    return False


def main() -> None:
    if not TOKEN or not PROJECT:
        log("VERCEL_TOKEN / VERCEL_PROJECT_ID not set in .env: the website will NOT be updated automatically")
    current = ""
    while True:
        url = tunnel_url()
        if url and url != current:
            current = url
            write(OUT, url)
            log(f"Tunnel address: {url}")
        if current and TOKEN and PROJECT and read(STATE) != current:
            if reachable(current):
                if sync_vercel(current):
                    write(STATE, current)
                    log(f"READY: open {WEBSITE or 'your Vercel website'} (engine at {current})")
            else:
                log("waiting for the tunnel address to answer...")
        time.sleep(10)


if __name__ == "__main__":
    main()
