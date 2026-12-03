"""Atomic JSON state file."""
from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable

MAX_RUNS = 50
MAX_DIGESTS = 50
MAX_CHANGES = 500


def default_state() -> dict[str, Any]:
    return {"sites": {}, "runs": {}, "digests": [], "changes": []}


def data_dir() -> Path:
    env = os.environ.get("KIROCREW_APP_DATA_DIR") or os.environ.get("KIROCREW_APP_DATA")
    if env:
        return Path(env).expanduser()
    home = os.environ.get("KIROCREW_HOME")
    base = Path(home).expanduser() if home else Path.home() / ".kiro" / "crew"
    return base / "apps" / "ghostwater-nightwatch" / "data"


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.lock = threading.RLock()

    def load(self) -> dict[str, Any]:
        with self.lock:
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return default_state()
            base = default_state()
            if isinstance(data, dict):
                base.update({k: v for k, v in data.items() if k in base})
            return base

    def save(self, state: dict[str, Any]) -> None:
        with self.lock:
            state["digests"] = state["digests"][-MAX_DIGESTS:]
            state["changes"] = state["changes"][-MAX_CHANGES:]
            if len(state["runs"]) > MAX_RUNS:
                keep = sorted(state["runs"].items(), key=lambda kv: kv[1].get("started_at", ""))
                state["runs"] = dict(keep[-MAX_RUNS:])
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".state.", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(state, fh, indent=2, ensure_ascii=False)
                os.replace(tmp, self.path)
            except BaseException:
                Path(tmp).unlink(missing_ok=True)
                raise

    def update(self, fn: Callable[[dict[str, Any]], Any]) -> Any:
        with self.lock:
            state = self.load()
            result = fn(state)
            self.save(state)
            return result
