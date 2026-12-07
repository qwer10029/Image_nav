#!/usr/bin/env bash
# Validate the component-ablation finalists on the held-out task set.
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

run v1_eo_r1 config/exp_comp_straight_v1_eo_r1.json
run v2_eo_r1 config/exp_comp_straight_v2_eo_r1.json
run v1_et_r0 config/exp_comp_straight_v1_et_r0.json
echo "=== finalists done $(date -Is) ==="
