"""Config, site-result reading and the Ghostwater engine call."""
from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

APP_ROOT = Path(__file__).resolve().parent.parent.parent
# Optional fields written by the Ghostwater engine; absent ones read as None.
SITE_EXTRA_FIELDS = (
    "inspection_conducted", "location_agreement", "success_story",
    "new_water_nearby", "footprint_source_detail",
    "kind", "state", "location_note",
)
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


@dataclass(frozen=True)
class Config:
    root: Path
    claims: Path
    data: Path

    @property
    def sites_dir(self) -> Path:
        return self.data / "sites"


def load_config(env: Optional[dict[str, str]] = None) -> Config:
    env = os.environ if env is None else env
    root = Path(env.get("GHOSTWATER_ROOT") or (APP_ROOT.parent / "ghostwater")).expanduser().resolve()
    claims = Path(env.get("GHOSTWATER_CLAIMS") or root / "data" / "claims" / "assam_all.json")
    # Order: GHOSTWATER_DATA/sites, <root>/data/sites, <root>/web/public/data/sites.
    if env.get("GHOSTWATER_DATA"):
        data = Path(env["GHOSTWATER_DATA"]).expanduser()
    elif (root / "data" / "sites").is_dir():
        data = root / "data"
    else:
        data = root / "web" / "public" / "data"
    return Config(root=root, claims=claims, data=data)


def read_site(cfg: Config, site_id: str) -> Optional[dict[str, Any]]:
    if not SAFE_ID.match(site_id):
        return None
    path = cfg.sites_dir / f"{site_id}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        mtime = path.stat().st_mtime
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    if isinstance(data.get("verdict"), str):
        data["verdict"] = [data["verdict"]]
    if not isinstance(data.get("verdict"), list):
        return None
    extra = {k: data.get(k) for k in SITE_EXTRA_FIELDS}
    return {
        **extra,
        "id": data.get("id", site_id),
        "name": data.get("name", ""),
        "district": data.get("district", ""),
        "lat": data.get("lat"),
        "lon": data.get("lon"),
        "thumb": data.get("thumb") if isinstance(data.get("thumb"), str) else None,
        "verdict": data["verdict"],
        "confidence": data["confidence"] if isinstance(data.get("confidence"), str) else "low",
        "evidence": data["evidence"] if isinstance(data.get("evidence"), dict) else {},
        "result_time": datetime.fromtimestamp(mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mtime": mtime,
    }


def list_sites(cfg: Config) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not cfg.sites_dir.is_dir():
        return out
    for p in sorted(cfg.sites_dir.glob("*.json")):
        if p.stem == "index":
            continue
        site = read_site(cfg, p.stem)
        if site and site.get("lat") is not None and site.get("lon") is not None:
            out[site["id"]] = site
    return out


def run_engine(cfg: Config, site_id: str, timeout: int = 900) -> None:
    """Re-run `ghostwater precompute` for one site; raises RuntimeError on failure."""
    if not SAFE_ID.match(site_id):
        raise RuntimeError("invalid site id")
    before = (cfg.sites_dir / f"{site_id}.json")
    before_mtime = before.stat().st_mtime if before.exists() else 0.0
    cmd = [
        "uv", "run", "ghostwater", "precompute",
        "--claims", str(cfg.claims), "--out", str(cfg.data),
        "--ids", site_id, "--force",
    ]
    try:
        proc = subprocess.run(
            cmd, cwd=cfg.root / "engine", capture_output=True, text=True, timeout=timeout
        )
    except FileNotFoundError as exc:
        raise RuntimeError(f"could not start engine: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("engine timed out") from exc
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:] or ["unknown error"]
        raise RuntimeError(f"engine exited {proc.returncode}: {tail[0][:200]}")
    after_mtime = before.stat().st_mtime if before.exists() else 0.0
    if after_mtime <= before_mtime:
        raise RuntimeError("engine did not update the site result (id missing from claims file?)")


IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".webp": "image/webp", ".svg": "image/svg+xml", ".gif": "image/gif",
               ".avif": "image/avif"}


def resolve_media(cfg: Config, rel: str) -> Optional[Path]:
    """Map a thumb path from site JSON to an image file inside the data dir, or None."""
    if not rel or "\x00" in rel:
        return None
    base = cfg.data.resolve()
    rel = rel.lstrip("/")
    for cand in (rel, rel[5:] if rel.startswith("data/") else None):
        if not cand:
            continue
        path = (base / cand).resolve()
        if base in path.parents and path.suffix.lower() in IMAGE_TYPES and path.is_file():
            return path
    return None


def requests_path() -> Path:
    """Local check-request queue (requests/queue.json); NIGHTWATCH_REQUESTS overrides it."""
    return Path(os.environ.get("NIGHTWATCH_REQUESTS") or APP_ROOT / "requests" / "queue.json")
