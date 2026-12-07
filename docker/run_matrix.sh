#!/usr/bin/env bash
# Run the 2x2 policy/localization matrix sequentially inside the Docker image.
# Usage: bash docker/run_matrix.sh TASKS_JSON SEEDS OUT_DIR [LIMIT]
set -euo pipefail
cd /workspace/go2_gs_image_nav
TASKS="${1:?tasks json required}"
SEEDS="${2:?comma-separated seeds required}"
OUT="${3:?output directory required}"
LIMIT="${4:-0}"
mkdir -p "$OUT"

run() {
  local label="$1" config="$2"
  echo "=== $label $(date -Is) config=$config ==="
  bash scripts/python.sh docker/eval_nav.py run \
    --config "$config" \
    --episodes-json "$TASKS" \
    --mode baseline \
    --label "$label" \
    --seeds "$SEEDS" \
    --limit "$LIMIT" \
    --resume \
    --out "$OUT/${label}.json"
}

run A config/exp_A_original.json
run B config/exp_B_straight.json
run C config/exp_C_localization.json
run D config/exp_D_both.json
echo "=== matrix done $(date -Is) ==="
