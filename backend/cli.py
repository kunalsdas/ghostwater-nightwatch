"""Stage commands for the Scout, Analyst and Scribe agents.

  python backend/cli.py plan    --max-sites 5 --out sites.json   (sites for search_scenes)
  python backend/cli.py requests [--refresh]                        (read requests/queue.json; --refresh
                                                                      first updates it from open GitHub issues
                                                                      via `gh`, read-only, GHOSTWATER_REPO, default kunalsdas/ghostwater)
  python backend/cli.py scout   --max-sites 5 --out queue.json [--mcp-scenes scenes.json] [--refresh-requests]
  python backend/cli.py analyst --queue queue.json --out results.json [--mcp-verdicts before.json]
  python backend/cli.py scribe  --results results.json --out digest.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from nightwatch import checkrequests  # noqa: E402
from nightwatch import engine as eng  # noqa: E402
from nightwatch import pipeline  # noqa: E402
from nightwatch import stac  # noqa: E402
from nightwatch.store import Store, data_dir  # noqa: E402


def _load(path):
    if not path:
        return None
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError):
        return None  # unreadable MCP output: use the fallback path
    return data if isinstance(data, dict) else None


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="nightwatch")
    sub = p.add_subparsers(dest="cmd", required=True)
    pl = sub.add_parser("plan"); pl.add_argument("--max-sites", type=int, default=5); pl.add_argument("--out", required=True)
    s = sub.add_parser("scout"); s.add_argument("--max-sites", type=int, default=5); s.add_argument("--out", required=True)
    s.add_argument("--mcp-scenes", help="JSON {site_id: search_scenes response} written by the Scout agent")
    s.add_argument("--refresh-requests", action="store_true",
                   help="update requests/queue.json from open check-request issues first (read-only)")
    rq = sub.add_parser("requests"); rq.add_argument("--refresh", action="store_true")
    a = sub.add_parser("analyst"); a.add_argument("--queue", required=True); a.add_argument("--out", required=True)
    a.add_argument("--mcp-verdicts", help="JSON {site_id: site_verdict response} taken before the engine run")
    c = sub.add_parser("scribe"); c.add_argument("--results", required=True); c.add_argument("--out", required=True)
    c.add_argument("--run-id", default="agent")
    args = p.parse_args(argv)
    ctx = pipeline.make_ctx(eng.load_config(), Store(data_dir() / "state.json"))
    if args.cmd == "requests" or (args.cmd == "scout" and args.refresh_requests):
        info = {}
        if getattr(args, "refresh", False) or getattr(args, "refresh_requests", False):
            info = checkrequests.refresh_from_github(os.environ.get("GHOSTWATER_REPO") or checkrequests.DEFAULT_REPO, eng.requests_path())
            print(f"refresh {info['status']}" + (f": {info['reason']}" if info["reason"] else ""))
        if args.cmd == "requests":
            queue = checkrequests.load_queue(eng.requests_path())
            print(json.dumps({"refresh": info or None, "requests": queue}, indent=2, ensure_ascii=False))
            return 0
    if args.cmd == "plan":
        out = {"sites": pipeline.scout_plan(ctx, args.max_sites * 4)}
    elif args.cmd == "scout":
        scenes = _load(args.mcp_scenes)
        if scenes is not None:
            ctx.mcp_search = lambda site, since: stac.count_from_mcp(scenes.get(site["id"]), since)
        out = pipeline.scout_stage(ctx, args.max_sites)
    elif args.cmd == "analyst":
        queue = json.loads(Path(args.queue).read_text())["queue"]
        before = _load(args.mcp_verdicts)
        if before is not None:
            ctx.mcp_verdict = lambda sid: stac.verdicts_from_mcp(before.get(sid))
        out = {"results": pipeline.analyst_stage(ctx, queue)}
    else:
        payload = json.loads(Path(args.results).read_text())
        out = pipeline.scribe_stage(ctx, payload["results"], args.run_id)
    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
