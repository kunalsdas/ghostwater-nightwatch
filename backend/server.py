"""Backend for ghostwater-nightwatch, a Kiro Crew app (standard library only).

Config: GHOSTWATER_ROOT (default ../ghostwater), GHOSTWATER_CLAIMS, GHOSTWATER_DATA.
State: state.json in the app data dir.
"""
import json
import os
import re
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from nightwatch import engine as eng  # noqa: E402
from nightwatch import checkrequests  # noqa: E402
from nightwatch import pipeline  # noqa: E402
from nightwatch.category import category_label, display_category  # noqa: E402
from nightwatch.worldwatch import read_world_watch  # noqa: E402
from nightwatch.siteview import clean_extras  # noqa: E402
from nightwatch.store import Store, data_dir  # noqa: E402
from nightwatch.verdicts import (ATTRIBUTION, evidence_line, normalize, priority_key,  # noqa: E402
                                 scrub, verdict_sentence)

PORT = int(os.environ.get("PORT", 9100))
APP_NAME = os.environ.get("KIROCREW_APP_NAME", "ghostwater-nightwatch")
BASE = "/api/apps/ghostwater-nightwatch"
MAX_SITES_LIMIT = 50
DEFAULT_MAX_SITES = 5
RUN_ID = re.compile(r"^[a-f0-9]{1,32}$")

REPO = os.environ.get("GHOSTWATER_REPO") or checkrequests.DEFAULT_REPO  # owner/name; enables "request a check" links
CFG = eng.load_config()
STORE = Store(data_dir() / "state.json")
CTX = pipeline.make_ctx(CFG, STORE)
_run_lock = threading.Lock()
_active = {"id": None}


def watchlist():
    state = STORE.load()["sites"]
    rows = []
    for sid, s in CTX.sites().items():
        st = state.get(sid, {})
        cat = display_category(s["verdict"], s.get("location_note"))
        rows.append({
            "category": cat, "category_label": category_label(cat),
            "id": sid, "name": scrub(str(s["name"] or "")), "district": scrub(str(s["district"] or "")),
            "verdict": list(normalize(s["verdict"])),
            "confidence": s["confidence"],
            "wording": verdict_sentence(s["verdict"], s["evidence"], s.get("location_note")),
            "evidence_line": evidence_line(s["evidence"], s["confidence"]),
            "thumb_url": (f"{BASE}/media/{s['thumb'].lstrip('/')}"
                          if s.get("thumb") and eng.resolve_media(CFG, s["thumb"]) else None),
            "last_checked": st.get("last_checked"),
            "last_verdict": st.get("last_verdict") or list(normalize(s["verdict"])),
            "new_scenes": st.get("new_scenes", 0),
            "last_error": st.get("last_error"),
            **clean_extras(s),
            "request_url": checkrequests.issue_url(REPO, {**s, **clean_extras(s)}),
        })
    rows.sort(key=lambda r: priority_key({"id": r["id"], "verdict": r["verdict"], "location_note": r["location_note"], "new_scenes": r["new_scenes"]}))
    for i, r in enumerate(rows, 1):
        r["priority"] = i
    return rows


SCHEDULE_SECONDS = 604800  # weekly cron in app.json


def latest_run_summary():
    """Latest run plus one status row per agent stage, built from the stored run record."""
    runs = list(STORE.load()["runs"].values())
    run = max(runs, key=lambda r: r.get("started_at") or "") if runs else None
    out = {"run": None, "stages": [], "schedule_seconds": SCHEDULE_SECONDS}
    if not run:
        return out
    steps = {s["name"]: s["status"] for s in run.get("steps", [])}
    results = run.get("results") or []
    failed = run.get("status") == "failed"
    order = ["scout", "analyst", "scribe"]
    items = {"scout": len(run.get("queue") or []), "analyst": len(results),
             "scribe": len((run.get("digest") or {}).get("lines") or [])}
    mcp_seen = any(r.get("before_source") == "mcp" for r in results)
    paths = {"scout": run.get("path"), "analyst": ("mcp" if mcp_seen else "direct") if results else None,
             "scribe": None}
    for i, name in enumerate(order):
        status = steps.get(name, "idle")
        if failed and status == "running":
            status = "failed"
        elif failed and status == "idle" and (i == 0 or steps.get(order[i - 1]) == "done"):
            status = "failed"
        out["stages"].append({"name": name, "status": status, "items": items[name],
                              "path": paths[name], "at": run.get("finished_at") or run.get("started_at")})
    out["run"] = {k: run.get(k) for k in ("id", "status", "started_at", "finished_at", "path", "error")}
    out["counts"] = {"queued": len(run.get("queue") or []),
                     "rechecked": sum(1 for r in results if r.get("status") == "ok"),
                     "moved": sum(1 for r in results if r.get("status") == "ok" and r.get("from") != r.get("to")),
                     "failed": sum(1 for r in results if r.get("status") != "ok"),
                     "changed": sum(1 for r in results if r.get("status") == "ok" and r.get("changed", r.get("from") != r.get("to")))}
    if out["run"]["error"]:
        out["run"]["error"] = scrub(out["run"]["error"])
    return out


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
                                    "world_watch": read_world_watch(CFG.data),
                                    "data_dir": str(CFG.sites_dir)})
        if p == f"{BASE}/digests":
            return self._json(200, {"digests": list(reversed(STORE.load()["digests"])),
                                    "attribution": ATTRIBUTION})
        if p == f"{BASE}/runs/latest":
            return self._json(200, latest_run_summary())
        if p.startswith(f"{BASE}/media/"):
            return self._media(urllib.parse.unquote(p[len(f"{BASE}/media/"):]))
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

    def _media(self, rel):
        path = eng.resolve_media(CFG, rel)
        if path is None:
            return self._json(404, {"error": "not found"})
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", eng.IMAGE_TYPES[path.suffix.lower()])
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "max-age=300")
        self._cors()
        self.end_headers()
        self.wfile.write(raw)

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
