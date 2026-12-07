# 实验记录

每次运行记录基线提交、实际参数与失败信息。对照实验使用相同场景、用例及随机种子，并标明单次结果或多次统计。

| 日期 | 提交 / 版本 | 假设与改动 | 场景 / 用例 / 种子 | 指标与结果 | 命令 / 日志 |
| --- | --- | --- | --- | --- | --- |
| 2026-11-26 | 教师初始基线 `de36403` | 复现原版导航 | 默认走廊，`case 0`，配置默认验证种子 9101 | 到达，12.5 秒，真实剩余 0.161 米，视觉接受 11 次，无碰撞或跌倒 | `bash scripts/run_go2_sim.sh --headless --case 0` |
| 2026-12-05 | `wip/straight-ekf` | 2×2：temporal/straight × 原版/新定位 | `tasks_36_seed7`，36 条 × 3 个种子 | A 44.4%、B 67.6%、C 60.2%、D 53.7%（≤0.35 m）；D 长任务 75%、0 超时 | `experiment_results/matrix_raw/`、`experiment_results/analysis/matrix.md` |
| 2026-12-05 | `wip/straight-ekf` | 2³：visual_hz/EKF/reanchor 消融 | `tasks_24_seed13`，24 条 × 2 个种子 | 原版 EKF / 1 Hz 下，reanchor +27.1 个百分点；全矩阵平均 +12.0 个百分点 | `experiment_results/analysis/components.md` |
| 2026-12-05 | `wip/straight-ekf` | 独立验证 `v1_eo_r1`、`v2_eo_r1`、`v1_et_r0` | `tasks_36_seed21`，36 条 × 3 个种子 | 80.6%、86.1%、68.5%（≤0.35 m）；`v2_eo_r1` 选为扫描基准 | `experiment_results/analysis/finalists.md` |
| 2026-12-05 | `wip/straight-ekf` | 小样本筛选的候选 `L08_V3` | `tasks_16_seed19`，15 条 × 2 个种子 | 30/30，进入 36×3 复核后为 82/108 | [筛选逐回合结果](experiment_results/sweep_interaction/combo_012.json) |
| 2026-12-05 | `wip/straight-ekf` | 36×3 最终验证参数候选 | `tasks_36_seed21`，36 条 × 3 个种子 | `v2_eo_r1` 86.1% 仍高于 L08_V3 75.9%、L06_V4 75.0%、L06_V2 80.6%、L08_V15 81.5%；L09_V3 76.9%，L08_V2 85.2%；两种 lookahead 下，3 Hz 均低于 2 Hz；0.8 与 0.9 的差距约 1 个百分点 | `experiment_results/analysis/final_validation.md` |

## 建议发布内容

建议在独立实验分支上发布三组主证据。现有 `docker` 分支是可复现的原版运行基线。

| 优先级 | 可报告结论 | 样本与配套材料 |
| --- | --- | --- |
| 主结果 | 原版定位固定时，直线后端 B 组 73/108（67.6%），temporal A 组 48/108（44.4%）。D 组总体 58/108，但长任务 27/36，比 B 组的 13/36 高。 | 36 条路线 × 3 个种子。[2×2 汇总](experiment_results/analysis/matrix.md)与 `experiment_results/matrix_raw/` |
| 机制对照 | 原版 EKF、1 Hz 固定时，开重锚定后从 29/48 提升到 42/48。15 对由失败转成功，2 对反向。跨全部八组计算，重锚定平均提高 12.0 个百分点。 | 24 条路线 × 2 个种子。[组件消融](experiment_results/analysis/components.md)与 `experiment_results/components/` |
| 推荐配置 | `v2_eo_r1` 为 93/108（86.1%）、严格 39/108（36.1%）、50 cm 内 100/108（92.6%），零超时、碰撞和跌倒。筛选冠军 `L08_V3` 从筛选的 30/30 降到 82/108。 | 36 条路线 × 3 个种子。[最终对照](experiment_results/analysis/final_validation.md)、[推荐配置](config/recommended.json)与验证逐回合 JSON |

主指标要求仿真报告到达且真实剩余距离 ≤0.35 m。主表试验的严格半径为 0.22 m；扫描改变停止半径时，`success_strict` 也随配置改变。原始 JSON 可用 `raw_status` 与 `actual_remaining_m` 按固定半径重新比较。种子重复属于同一路线，成对计数和差值按描述性结果报告。候选配置复用了 seed21 任务集，场景仅覆盖当前走廊地图。

发布时保留运行器、核心任务清单、对应配置、逐回合 JSON 和汇总。本分支保留用于说明小样本筛选局限的候选试验。演示帧、早期临时探测、`docker/results/` 的本地原始运行目录和缓存暂留本地。验证数据分布在 `experiment_results/` 下的 `validation/`、`validation_final/`、`validation_l08v2/` 和 `validation_l09v3/`。

### 复现命令

在 Docker 的 `sim` 服务启动且依赖就绪后，从宿主检出目录执行。输出路径与存档分开。

```bash
docker compose exec -T sim bash docker/run_matrix.sh \
  docker/tasks_36_seed7.json 101,102,103 docker/results/release-matrix
docker compose exec -T sim bash docker/run_components.sh \
  docker/tasks_24_seed13.json 101,102 docker/results/release-components
docker compose exec -T sim bash docker/run_finalists.sh \
  docker/tasks_36_seed21.json 101,102,103 docker/results/release-validation
docker compose exec -T sim bash docker/run_selected.sh \
  docker/tasks_36_seed21.json 101,102,103 docker/results/release-confirmation \
  L08_V3=config/interaction_v2eo_r1_combo_012.json \
  L09_V3=config/l09v3_L09_V3.json L08_V2=config/l08v2_L08_V2.json
```

逐回合结果使用同一标签下的任务、种子和配置哈希。下列命令重跑筛选候选和其余三组验证配置。

```bash
docker compose exec -T sim bash docker/run_selected.sh docker/tasks_16_seed19.json 101,102 docker/results/release-screen combo_012=config/interaction_v2eo_r1_combo_012.json
docker compose exec -T sim bash docker/run_selected.sh docker/tasks_36_seed21.json 101,102,103 docker/results/release-other-validation L06_V2=config/interaction_v2eo_r1_combo_002.json L06_V4=config/interaction_v2eo_r1_combo_006.json L08_V15=config/interaction_v2eo_r1_combo_008.json
```

从现有归档复算主矩阵，无需启动仿真。

```bash
python3 docker/analyze_results.py experiment_results/matrix_raw/{A,B,C,D}.json \
  --out docker/results/release-matrix-summary
```

## 新记录模板

- 日期与提交
- 假设、对照组和改动
- GPU、驱动、Python、CUDA 与依赖版本
- 地图、目标、用例、种子与配置差异
- 完整复现命令、重复次数与日志位置
- 到达状态、仿真用时、真实及估计剩余距离、视觉更新、碰撞及跌倒
- 观察、失败原因与后续验证
