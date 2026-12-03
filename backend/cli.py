"""Stage commands for the Scout, Analyst and Scribe agents.

  python backend/cli.py scout   --max-sites 5 --out queue.json
  python backend/cli.py analyst --queue queue.json --out results.json
  python backend/cli.py scribe  --results results.json --out digest.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from nightwatch import engine as eng  # noqa: E402
from nightwatch import pipeline  # noqa: E402
from nightwatch.store import Store, data_dir  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="nightwatch")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scout"); s.add_argument("--max-sites", type=int, default=5); s.add_argument("--out", required=True)
    a = sub.add_parser("analyst"); a.add_argument("--queue", required=True); a.add_argument("--out", required=True)
    c = sub.add_parser("scribe"); c.add_argument("--results", required=True); c.add_argument("--out", required=True)
    c.add_argument("--run-id", default="agent")
    args = p.parse_args(argv)
    ctx = pipeline.make_ctx(eng.load_config(), Store(data_dir() / "state.json"))
    if args.cmd == "scout":
        out = pipeline.scout_stage(ctx, args.max_sites)
    elif args.cmd == "analyst":
        queue = json.loads(Path(args.queue).read_text())["queue"]
        out = {"results": pipeline.analyst_stage(ctx, queue)}
    else:
        payload = json.loads(Path(args.results).read_text())
        out = pipeline.scribe_stage(ctx, payload["results"], args.run_id)
    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
