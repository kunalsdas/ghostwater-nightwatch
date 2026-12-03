"""Backend for ghostwater-nightwatch, a Kiro Crew app (standard library only).

Config: GHOSTWATER_ROOT (default ../ghostwater), GHOSTWATER_CLAIMS, GHOSTWATER_DATA.
State: state.json in the app data dir.
"""
import json
import os
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from nightwatch import engine as eng  # noqa: E402
from nightwatch import pipeline  # noqa: E402
from nightwatch.store import Store, data_dir  # noqa: E402
from nightwatch.verdicts import (ATTRIBUTION, evidence_line, normalize, priority_key,  # noqa: E402
                                 scrub, verdict_sentence)

PORT = int(os.environ.get("PORT", 9100))
APP_NAME = os.environ.get("KIROCREW_APP_NAME", "ghostwater-nightwatch")
BASE = "/api/apps/ghostwater-nightwatch"
MAX_SITES_LIMIT = 50
DEFAULT_MAX_SITES = 5
RUN_ID = re.compile(r"^[a-f0-9]{1,32}$")

CFG = eng.load_config()
STORE = Store(data_dir() / "state.json")
CTX = pipeline.make_ctx(CFG, STORE)
_run_lock = threading.Lock()
_active = {"id": None}


def scrub_value(v):
    """Scrub banned words from any text inside a value copied from source data."""
    if isinstance(v, str):
        return scrub(v)
    if isinstance(v, dict):
        return {k: scrub_value(x) for k, x in v.items()}
    if isinstance(v, list):
        return [scrub_value(x) for x in v]
    return v


def watchlist():
    state = STORE.load()["sites"]
    rows = []
    for sid, s in CTX.sites().items():
        st = state.get(sid, {})
        rows.append({
            "id": sid, "name": scrub(s["name"]), "district": scrub(s["district"]),
            "verdict": list(normalize(s["verdict"])),
            "confidence": s["confidence"],
            "wording": verdict_sentence(s["verdict"], s["evidence"]),
            "evidence_line": evidence_line(s["evidence"], s["confidence"]),
            "last_checked": st.get("last_checked"),
            "last_verdict": st.get("last_verdict") or list(normalize(s["verdict"])),
            "new_scenes": st.get("new_scenes", 0),
            "last_error": st.get("last_error"),
            **{k: scrub_value(s.get(k)) for k in eng.SITE_EXTRA_FIELDS},
        })
    rows.sort(key=lambda r: priority_key({"id": r["id"], "verdict": r["verdict"], "new_scenes": r["new_scenes"]}))
    for i, r in enumerate(rows, 1):
        r["priority"] = i
    return rows


def start_check(max_sites):
    with _run_lock:
        if _active["id"]:
            run = STORE.load()["runs"].get(_active["id"])
            if run and run["status"] in ("queued", "running"):
                return run["id"], False
        run = pipeline.new_run(CTX, max_sites)
        _active["id"] = run["id"]

    def work():
        try:
            pipeline.execute_run(CTX, run["id"], max_sites)
        finally:
            _active["id"] = None

    threading.Thread(target=work, daemon=True).start()
    return run["id"], True


def mark_interrupted():
    def apply(st):
        for r in st["runs"].values():
            if r["status"] in ("queued", "running"):
                r["status"] = "failed"
                r["error"] = "Interrupted by a restart."
    STORE.update(apply)


class Handler(BaseHTTPRequestHandler):
    def _path(self):
        return self.path.split("?", 1)[0].rstrip("/") or "/"

    def do_GET(self):
        p = self._path()
        if p == "/health":
            return self._json(200, {"status": "ok", "app": APP_NAME})
        if p == f"{BASE}/status":
            return self._json(200, {"app": APP_NAME, "version": "0.1.0"})
        if p == f"{BASE}/sites":
            st = STORE.load()
            return self._json(200, {"sites": watchlist(), "attribution": ATTRIBUTION,
                                    "changes": list(reversed(st["changes"]))[:100],
                                    "data_dir": str(CFG.sites_dir)})
        if p == f"{BASE}/digests":
            return self._json(200, {"digests": list(reversed(STORE.load()["digests"])),
                                    "attribution": ATTRIBUTION})
        m = re.fullmatch(re.escape(BASE) + r"/runs/([^/]+)", p)
        if m:
            run = STORE.load()["runs"].get(m.group(1)) if RUN_ID.match(m.group(1)) else None
            return self._json(200, run) if run else self._json(404, {"error": "run not found"})
        self._json(404, {"error": "not found"})

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _cors(self):
        # No auth, no secrets, bound to 127.0.0.1: open CORS lets the standalone preview call it.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_POST(self):
        if self._path() != f"{BASE}/check":
            return self._json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}") if length else {}
            n = int(body.get("max_sites", DEFAULT_MAX_SITES))
        except (ValueError, TypeError, AttributeError):
            return self._json(400, {"error": "max_sites must be an integer"})
        if not 1 <= n <= MAX_SITES_LIMIT:
            return self._json(400, {"error": f"max_sites must be 1 to {MAX_SITES_LIMIT}"})
        run_id, started = start_check(n)
        self._json(202, {"run_id": run_id, "started": started})

    def _json(self, code, data):
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self._cors()
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    """Listener whose address-reuse flag is bound to the platform (see scaffold note)."""

    allow_reuse_address = not sys.platform.startswith("win")
    daemon_threads = True


if __name__ == "__main__":
    mark_interrupted()
    print(f"{APP_NAME} backend on port {PORT}; ghostwater data: {CFG.sites_dir}")
    Server(("127.0.0.1", PORT), Handler).serve_forever()
