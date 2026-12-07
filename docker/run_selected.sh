#!/usr/bin/env bash
# Run an explicit list of label=config pairs on a task set.
# Usage: bash docker/run_selected.sh TASKS_JSON SEEDS OUT_DIR label=config [...]
set -euo pipefail
cd /workspace/go2_gs_image_nav
TASKS="${1:?tasks json required}"
SEEDS="${2:?comma-separated seeds required}"
OUT="${3:?output directory required}"
shift 3
mkdir -p "$OUT"
for item in "$@"; do
  label="${item%%=*}"
  config="${item#*=}"
  echo "=== $label $(date -Is) config=$config ==="
  bash scripts/python.sh docker/eval_nav.py run \
    --config "$config" \
    --episodes-json "$TASKS" \
    --mode baseline \
    --label "$label" \
    --seeds "$SEEDS" \
    --resume \
    --out "$OUT/${label}.json"
done
echo "=== selected done $(date -Is) ==="
