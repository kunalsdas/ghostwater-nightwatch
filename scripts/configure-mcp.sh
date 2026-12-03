#!/usr/bin/env bash
# Writes local copies of agents/*.json with {{GHOSTWATER_ROOT}} replaced by an absolute path.
# Output goes to agents/.local/ (gitignored). Use it if Kiro Crew does not expand the placeholder.
# Usage: GHOSTWATER_ROOT=/path/to/ghostwater scripts/configure-mcp.sh
set -euo pipefail

app_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
root_in="${GHOSTWATER_ROOT:-$app_root/../ghostwater}"
if [ ! -d "$root_in" ]; then
  echo "GHOSTWATER_ROOT not found: $root_in" >&2
  exit 1
fi
root="$(cd "$root_in" && pwd)"

out="$app_root/agents/.local"
mkdir -p "$out"
for name in scout analyst; do
  GW_ROOT="$root" python3 - "$app_root/agents/$name.json" "$out/$name.json" <<'PY'
import json, os, sys
src, dst = sys.argv[1:3]
text = open(src, encoding="utf-8").read().replace("{{GHOSTWATER_ROOT}}", os.environ["GW_ROOT"])
json.loads(text)  # fail early if the substitution broke the JSON
open(dst, "w", encoding="utf-8").write(text)
PY
  echo "wrote agents/.local/$name.json"
done
