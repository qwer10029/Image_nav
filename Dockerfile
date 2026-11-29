# Linux environment for Go2 image-goal navigation.
# CUDA compute comes from the host driver. Docker Desktop on Windows does not
# pass NVIDIA OpenGL/EGL, so MuJoCo's offscreen view uses OSMesa. 3DGS stays on the GPU.
# Ubuntu 22.04 ships Python 3.10, which matches the Torch cu128 wheels.
# Docker Hub is not reachable directly; DaoCloud mirrors library/ubuntu.
FROM docker.m.daocloud.io/library/ubuntu:22.04

# Apt prompts, UTF-8 for the Chinese UI, and live container logs.
# PyPI mirrors, MuJoCo, the display, and gsplat compile flags are applied
# at container start by docker-compose.yml and docker/entrypoint.sh.
ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONUNBUFFERED=1

# The base image has no CA bundle, so this first fetch is HTTP.
# Package signatures are still checked. Drop the image's archive.ubuntu.com
# list so apt uses only the Tsinghua jammy mirror.
RUN rm -f /etc/apt/sources.list.d/ubuntu.sources \
    && printf '%s\n' \
        'deb http://mirrors.tuna.tsinghua.edu.cn/ubuntu/ jammy main restricted universe multiverse' \
        'deb http://mirrors.tuna.tsinghua.edu.cn/ubuntu/ jammy-updates main restricted universe multiverse' \
        'deb http://mirrors.tuna.tsinghua.edu.cn/ubuntu/ jammy-backports main restricted universe multiverse' \
        'deb http://mirrors.tuna.tsinghua.edu.cn/ubuntu/ jammy-security main restricted universe multiverse' \
        > /etc/apt/sources.list \
    && printf 'Acquire::Retries "3";\n' > /etc/apt/apt.conf.d/80-retries \
    && apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# CA is installed, so every later package uses HTTPS. Each batch is its own
# layer: a dropped connection rebuilds that batch, not the ones above it.
RUN printf '%s\n' \
        'deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ jammy main restricted universe multiverse' \
        'deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ jammy-updates main restricted universe multiverse' \
        'deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ jammy-backports main restricted universe multiverse' \
        'deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ jammy-security main restricted universe multiverse' \
        > /etc/apt/sources.list

RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 \
        python3-dev \
        python3-pip \
        python3-tk \
    && ln -sf /usr/bin/python3 /usr/bin/python \
    && rm -rf /var/lib/apt/lists/*

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        ninja-build \
        cmake \
    && rm -rf /var/lib/apt/lists/*

RUN apt-get update && apt-get install -y --no-install-recommends \
        libosmesa6 \
        libgl1 \
        libglib2.0-0 \
        libgomp1 

RUN apt-get update && apt-get install -y --no-install-recommends \
        xvfb \
        x11vnc \
        novnc \
        python3-websockify \
        openbox \
        x11-utils \
        xdotool \
        wmctrl 

RUN apt-get update && apt-get install -y --no-install-recommends \
        fonts-dejavu-core \
        fonts-wqy-microhei \
    && fc-cache -f 

RUN python3 -m pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple/ uv

ENV PATH=/opt/venv/bin:/opt/cuda/bin:${PATH}

COPY requirements-repro.txt /tmp/requirements-repro.txt
# gsplat is compiled on first start, once the container can see the GPU.
# The cu128 index line is dropped here; this install passes the SJTU mirror itself.
RUN grep -v -e '^gsplat' -e 'download.pytorch.org' /tmp/requirements-repro.txt \
        > /tmp/requirements-build.txt \
    && uv venv /opt/venv --python python3 \
    && UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple/ \
       UV_EXTRA_INDEX_URL=https://mirror.sjtu.edu.cn/pytorch-wheels/cu128/ \
       UV_INDEX_STRATEGY=unsafe-best-match \
       UV_LINK_MODE=copy \
       UV_HTTP_TIMEOUT=600 \
       uv pip install --python /opt/venv/bin/python -r /tmp/requirements-build.txt

COPY scripts/install_cuda.py /opt/cuda-src/scripts/install_cuda.py
RUN python3 /opt/cuda-src/scripts/install_cuda.py \
    && ln -s /opt/cuda-src/.cuda /opt/cuda \
    && nvcc --version

COPY docker/novnc-index.html /usr/share/novnc/index.html
COPY docker/entrypoint.sh /opt/go2-entrypoint.sh
RUN chmod +x /opt/go2-entrypoint.sh

WORKDIR /workspace/go2_gs_image_nav
EXPOSE 6080
ENTRYPOINT ["/opt/go2-entrypoint.sh"]
