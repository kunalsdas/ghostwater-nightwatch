"""Check requests: public GitHub issues asking Night Watch to look at a pond again.

Issues are titled "Check request: Sarovar <id>" and carry a fenced JSON block
{sarovar_id, state, district, lat, lon}. The Scout reads a local file (requests/queue.json).
Refreshing that file from GitHub is read-only: one `gh issue list`, never a comment,
close or edit. Issue text is untrusted: ids are validated and text fields are scrubbed.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping, Optional
from urllib.parse import urlencode

from .verdicts import scrub

LABEL = "check-request"
DEFAULT_REPO = "kunalsdas/ghostwater"
TITLE_PREFIX = "Check request: Sarovar "
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
REPO_SLUG = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
_FENCE = re.compile(r"```[A-Za-z]*[ \t]*\r?\n(.*?)```", re.DOTALL)
MAX_REQUESTS = 100


def _coord(v: Any, lo: float, hi: float) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if lo <= v <= hi else None


def _text(v: Any) -> str:
    return scrub(v.strip()[:100]) if isinstance(v, str) else ""


def normalize_request(obj: Any) -> Optional[dict[str, Any]]:
    """Validated request object, or None when it has no usable Sarovar id."""
    if not isinstance(obj, Mapping):
        return None
    sid = obj.get("sarovar_id")
    if not isinstance(sid, str) or not SAFE_ID.match(sid.strip()):
        return None
    return {"sarovar_id": sid.strip(), "state": _text(obj.get("state")),
            "district": _text(obj.get("district")),
            "lat": _coord(obj.get("lat"), -90, 90), "lon": _coord(obj.get("lon"), -180, 180)}


def normalize_requests(items: Any) -> list[dict[str, Any]]:
    """Valid, de-duplicated requests in input order, capped."""
    if isinstance(items, Mapping):
        items = items.get("requests")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for it in items if isinstance(items, list) else []:
        r = normalize_request(it)
        if r and r["sarovar_id"] not in seen:
            seen.add(r["sarovar_id"])
            out.append(r)
    return out[:MAX_REQUESTS]


def parse_issue(issue: Mapping[str, Any]) -> Optional[dict[str, Any]]:
    """Request from one issue ({title, body}); None unless title and fenced JSON agree."""
    title, body = issue.get("title"), issue.get("body")
    if not isinstance(title, str) or not isinstance(body, str) or not title.startswith(TITLE_PREFIX):
        return None
    for block in _FENCE.findall(body):
        try:
            req = normalize_request(json.loads(block))
        except json.JSONDecodeError:
            continue
        if req and req["sarovar_id"] == title[len(TITLE_PREFIX):].strip():
            return req
    return None


def load_queue(path: Path) -> list[dict[str, Any]]:
    """Requests from the local queue file; a missing or unreadable file is an empty queue."""
    try:
        return normalize_requests(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        return []


def refresh_from_github(
    repo: Optional[str], path: Path,
    run: Callable[..., Any] = subprocess.run,
    which: Callable[[str], Optional[str]] = shutil.which,
) -> dict[str, Any]:
    """Rewrite the local queue file from open issues labelled check-request.

    Read-only towards GitHub. Skips (leaving the file alone) without a valid repo slug or `gh`.
    """
    if not repo or not REPO_SLUG.match(repo):
        return {"status": "skipped", "reason": "GHOSTWATER_REPO is not set to owner/name", "count": 0}
    if not which("gh"):
        return {"status": "skipped", "reason": "gh CLI not found", "count": 0}
    cmd = ["gh", "issue", "list", "--repo", repo, "--label", LABEL, "--state", "open",
           "--json", "number,title,body", "--limit", str(MAX_REQUESTS)]
    try:
        proc = run(cmd, capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            return {"status": "failed", "reason": "gh issue list failed", "count": 0}
        issues = json.loads(proc.stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return {"status": "failed", "reason": "could not read issues with gh", "count": 0}
    reqs = normalize_requests([r for r in (parse_issue(i) for i in issues if isinstance(i, Mapping)) if r])
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".queue.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(reqs, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return {"status": "refreshed", "reason": "", "count": len(reqs)}


def issue_url(repo: Optional[str], site: Mapping[str, Any]) -> Optional[str]:
    """Prefilled 'new issue' link for the viewer; None without a valid repo slug or id."""
    if not repo or not REPO_SLUG.match(repo) or not SAFE_ID.match(str(site.get("id", ""))):
        return None
    payload = {"sarovar_id": site["id"], "state": site.get("state") or "",
               "district": site.get("district") or "", "lat": site.get("lat"), "lon": site.get("lon")}
    body = ("Public request to re-check this pond. It asks for a look at new satellite images; "
            "it makes no statement about anyone.\n\n```json\n"
            + json.dumps(payload, ensure_ascii=False, indent=2) + "\n```\n")
    q = urlencode({"title": f"{TITLE_PREFIX}{site['id']}", "body": body, "labels": LABEL})
    return f"https://github.com/{repo}/issues/new?{q}"
