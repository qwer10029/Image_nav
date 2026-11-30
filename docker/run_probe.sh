#!/bin/bash
set -euo pipefail
cd /workspace/go2_gs_image_nav
export MUJOCO_GL="${MUJOCO_GL:-osmesa}"
export GS_NAV_PYTHON="${GS_NAV_PYTHON:-/opt/venv/bin/python}"
export GS_NAV_CUDA_HOME="${GS_NAV_CUDA_HOME:-/opt/cuda}"
export CUDA_HOME="$GS_NAV_CUDA_HOME"
export PATH="$CUDA_HOME/bin:${PATH}"
export TORCH_CUDA_ARCH_LIST="${TORCH_CUDA_ARCH_LIST:-8.9}"
export MAX_JOBS="${MAX_JOBS:-4}"
export PYTHONUNBUFFERED=1
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY || true
if grep -q $'\r' scripts/*.sh docker/run_probe.sh; then
  sed -i 's/\r$//' scripts/*.sh docker/run_probe.sh
fi
if [[ ! -f .deps/.setup-ok ]]; then
  echo "第一次运行：编译 gsplat CUDA 扩展"
  bash scripts/setup.sh
  touch .deps/.setup-ok
fi
exec bash scripts/python.sh docker/probe_localization.py
