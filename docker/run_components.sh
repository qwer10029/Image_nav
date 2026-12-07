#!/usr/bin/env bash
# Run the 2^3 visual_hz / EKF / reanchor ablation for one backend.
# Usage: bash docker/run_components.sh TASKS_JSON SEEDS OUT_DIR
set -euo pipefail
cd /workspace/go2_gs_image_nav
TASKS="${1:?tasks json required}"
SEEDS="${2:?comma-separated seeds required}"
OUT="${3:?output directory required}"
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
    --resume \
    --out "$OUT/${label}.json"
}

for v in 1 2; do
  for e in o t; do
    for r in 0 1; do
      run "v${v}_e${e}_r${r}" "config/exp_comp_straight_v${v}_e${e}_r${r}.json"
    done
  done
done
echo "=== components done $(date -Is) ==="
