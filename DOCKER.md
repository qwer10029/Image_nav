# Docker 复现

这条路径给没有现成 WSL 环境的人。组员在 WSL 里复现基线时，仍按 [PROJECT_STATUS.md](PROJECT_STATUS.md) 使用 `main`，不需要本文件。

容器可以删。代码和场景在检出目录里，gsplat 编译结果在 Docker 命名卷 `go2-deps`、`go2-torch-ext`、`go2-uv-cache` 里。`docker compose stop` 或删掉容器之后，再执行 `docker compose up` 会挂回这些卷。不要执行 `docker compose down -v`，那会删掉编译缓存。

需要 Docker Desktop、能把 NVIDIA GPU 传进容器的驱动、与 CUDA 12.8 匹配的驱动，以及 Git LFS。镜像里是 Ubuntu 22.04、Python 3.10 和 PyTorch 2.7.1+cu128。默认按 RTX 4060（计算能力 8.9）编译 gsplat。其他 GPU 在第一次编译前设置 `TORCH_CUDA_ARCH_LIST`。

```bash
git clone --branch experiments/navigation-ablation https://github.com/qwer10029/Image_nav.git
cd Image_nav
git lfs pull
docker compose up --build
```

浏览器打开 http://localhost:6080/ 。第一次会构建镜像，并在空卷里编译 gsplat。宿主机目录名叫 `Image_nav` 也可以，compose 会把它挂到容器内的 `/workspace/go2_gs_image_nav`。

导航实验的配置、已归档结果和复现命令见 [实验记录](EXPERIMENTS.md)。
