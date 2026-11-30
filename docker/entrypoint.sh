#!/bin/bash
# Virtual desktop for the Tk simulator, plus one-time CUDA extension setup.
set -euo pipefail

ROOT=/workspace/go2_gs_image_nav
if [[ ! -f "$ROOT/scripts/run_go2_sim.sh" ]]; then
  echo "项目未挂载到 $ROOT。请在 Image_nav 目录执行 docker compose up。" >&2
  exit 1
fi
cd "$ROOT"

export DISPLAY="${DISPLAY:-:1}"
export MUJOCO_GL="${MUJOCO_GL:-osmesa}"
export GS_NAV_PYTHON="${GS_NAV_PYTHON:-/opt/venv/bin/python}"
export GS_NAV_CUDA_HOME="${GS_NAV_CUDA_HOME:-/opt/cuda}"
export CUDA_HOME="$GS_NAV_CUDA_HOME"
export PATH="$CUDA_HOME/bin:${PATH}"
export TORCH_CUDA_ARCH_LIST="${TORCH_CUDA_ARCH_LIST:-8.9}"
# nvcc parallelism for the first-start gsplat build. This Docker VM has about
# 16GB; more than 6 jobs runs the compiler out of memory.
export MAX_JOBS="${MAX_JOBS:-6}"
export UV_INDEX_URL="${UV_INDEX_URL:-https://pypi.tuna.tsinghua.edu.cn/simple/}"
export UV_EXTRA_INDEX_URL="${UV_EXTRA_INDEX_URL:-https://mirror.sjtu.edu.cn/pytorch-wheels/cu128/}"

# Launch scripts are bash. A Windows checkout stores them as CRLF.
if grep -q $'\r' scripts/*.sh; then
  sed -i 's/\r$//' scripts/*.sh
fi

pids=()
cleanup() {
  local pid
  for pid in "${pids[@]+"${pids[@]}"}"; do
    kill "$pid" 2>/dev/null || true
  done
}
trap cleanup EXIT INT TERM

# docker compose stop keeps this container's /tmp. The old Xvfb is dead,
# but /tmp/.X1-lock still names its PID, so the next start refuses display :1.
display_num="${DISPLAY#:}"
rm -f "/tmp/.X${display_num}-lock" "/tmp/.X11-unix/X${display_num}"

echo "启动虚拟桌面。浏览器打开 http://localhost:6080/"
Xvfb "$DISPLAY" -screen 0 1440x900x24 -ac +extension GLX +render -noreset >/tmp/xvfb.log 2>&1 &
pids+=($!)
ready=0
for _ in $(seq 1 50); do
  if xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 0.1
done
if [[ "$ready" -ne 1 ]]; then
  echo "虚拟桌面没有起来。Xvfb 日志：" >&2
  cat /tmp/xvfb.log >&2 || true
  exit 1
fi
openbox >/tmp/openbox.log 2>&1 &
pids+=($!)
x11vnc -display "$DISPLAY" -localhost -rfbport 5900 -forever -shared -nopw -xkb -noxdamage >/tmp/x11vnc.log 2>&1 &
pids+=($!)
websockify --web /usr/share/novnc 6080 localhost:5900 >/tmp/websockify.log 2>&1 &
pids+=($!)

if ! "$GS_NAV_PYTHON" -c "import torch; raise SystemExit(0 if torch.cuda.is_available() else 1)"; then
  echo "容器里看不到 GPU。请用 docker compose up，并确认 Docker Desktop 能使用这张 RTX 4060。" >&2
  exit 1
fi

if [[ ! -f .deps/.setup-ok ]]; then
  echo "第一次启动：安装 gsplat 并编译 CUDA 扩展，通常需要几分钟。"
  xmessage -display "$DISPLAY" -center -timeout 900 \
    "第一次启动正在编译 gsplat。完成后仿真窗口会自动出现，进度见 docker compose logs。" >/dev/null 2>&1 &
  notice=$!
  pids+=($notice)
  bash scripts/setup.sh
  touch .deps/.setup-ok
  kill "$notice" 2>/dev/null || true
  echo "CUDA 渲染扩展已就绪。"
fi

(
  for _ in $(seq 1 240); do
    if xdotool search --name "Go2" >/dev/null 2>&1; then
      wmctrl -r "Go2" -b add,maximized_vert,maximized_horz || true
      exit 0
    fi
    sleep 2
  done
) &
pids+=($!)

echo "正在加载 Unitree Go2、3DGS 场景和导航权重…"
bash scripts/run_go2_sim.sh "$@" &
sim=$!
wait "$sim"
