"""Multi-task evaluation for Go2 3DGS image-goal navigation.

Generates reproducible start/goal pairs on the existing map and runs one of:
  - baseline: TemporalPolicy (shipped)
  - straight: pure-pursuit to the current visual subgoal (no learned policy)
  - door:     baseline policy + door-aware subgoal update
  - straight_door: straight controller + door-aware subgoal update

Examples (inside the Docker image):
  python docker/eval_nav.py generate --episodes 12 --seed 7
  python docker/eval_nav.py run --mode baseline --episodes-json docker/eval_tasks.json
"""
import argparse
import gc
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config" / "baseline.json"

from go2_gs_image_nav.configuration import load_config  # noqa: E402
from go2_gs_image_nav.control import RouteFollower  # noqa: E402
from go2_gs_image_nav.geometry import wrap  # noqa: E402
from go2_gs_image_nav.gsnav.guide import VisualGuide, along  # noqa: E402
from go2_gs_image_nav.gsnav.live_sim import Session  # noqa: E402
from go2_gs_image_nav.gsnav.navigator import TemporalNavigator  # noqa: E402
from go2_gs_image_nav.gsnav.scene import Scene, perturb_image  # noqa: E402


def save_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    temporary.replace(path)


def route_length(route):
    return float(np.linalg.norm(np.diff(np.asarray(route), axis=0), axis=1).sum())


def route_min_clearance(scene, route):
    route = np.asarray(route, float)
    points = []
    for a, b in zip(route[:-1], route[1:]):
        n = max(2, int(np.linalg.norm(b - a) / 0.05) + 1)
        points.append(a + (b - a) * np.linspace(0., 1., n)[:, None])
    points = np.vstack(points) if points else route
    ij = scene.map.cells(points)
    if not np.all((ij >= 0) & (ij < scene.map.free.shape)):
        return 0.
    if not np.all(scene.map.free[ij[:, 0], ij[:, 1]]):
        return 0.
    return float(scene.map.clearance[ij[:, 0], ij[:, 1]].min())


def generate(config, count, seed, out):
    scene = Scene(config)
    rng = np.random.default_rng(seed)
    cells = scene.cells
    clear = scene.map.clearance[cells[:, 0], cells[:, 1]]
    candidates = cells[clear > 0.50]
    world = scene.map.world(candidates)
    bins = [("short", 2.0, 4.0), ("medium", 4.0, 7.0), ("long", 7.0, 12.0)]
    per_bin = max(1, count // len(bins))
    selected = {name: [] for name, _, _ in bins}
    seen = set()
    for _ in range(max(400, count * 200)):
        if all(len(selected[name]) >= per_bin for name, _, _ in bins):
            break
        i, j = rng.choice(len(world), 2, replace=False)
        if abs(int(i) - int(j)) < 4:
            continue
        a, b = world[i], world[j]
        key = (round(float(a[0]), 2), round(float(a[1]), 2),
               round(float(b[0]), 2), round(float(b[1]), 2))
        if key in seen:
            continue
        try:
            route = scene.planner.path(a, b)
        except Exception:
            continue
        length = route_length(route)
        mc = route_min_clearance(scene, route)
        if mc < 0.33:
            continue
        for name, lo, hi in bins:
            if lo <= length < hi and len(selected[name]) < per_bin:
                goal_yaw = math.atan2(route[-1][1] - route[-2][1],
                                      route[-1][0] - route[-2][0])
                selected[name].append(dict(
                    id=f"{name}-{len(selected[name]):02d}",
                    bin=name, start=[float(a[0]), float(a[1]), float(rng.uniform(-math.pi, math.pi))],
                    goal=[float(b[0]), float(b[1]), float(goal_yaw)],
                    geodesic_m=length, min_clearance_m=mc, seed=seed))
                seen.add(key)
                break
    tasks = [t for name, _, _ in bins for t in selected[name]]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dict(config=str(DEFAULT_CONFIG), seed=seed, tasks=tasks), indent=2))
    print(json.dumps(dict(tasks=len(tasks), by_bin={k: len(v) for k, v in selected.items()},
                          out=str(out)), ensure_ascii=False))


def straight_reference(self):
    if self.frame is None or self.follower is None or self.tracker.x is None:
        return np.zeros(2)
    stopping = getattr(self, "stopping_radius", self.robot["goal_radius_m"])
    if np.linalg.norm(self.tracker.x[:2] - self.goal.navigation_position_xy) <= stopping:
        self.follower.completed = True
        return np.zeros(2)
    if self.last_key == self.frame.frame_id:
        return self.last_command.copy()
    self.guide.update(self.tracker.x[:2], self.goal.navigation_position_xy)
    target = np.asarray(self.guide.target, float)
    delta = target - self.tracker.x[:2]
    error = float(wrap(math.atan2(delta[1], delta[0]) - self.tracker.x[2]))
    max_speed = float(self.robot["maximum_speed"])
    max_turn = float(self.robot["maximum_turn"])
    wz = float(np.clip(1.6 * error, -max_turn, max_turn))
    # Turn in place for a large heading error, then drive straight.
    vx = 0.0 if abs(error) > 0.70 else max_speed
    self.last_command = np.array([vx, wz])
    self.last_key = self.frame.frame_id
    return self.last_command.copy()


def door_update(self, current_xy, final_xy):
    """Route-local gate heuristic.

    Finds the first narrow point on the route, and when close to it sets the
    subgoal to a ghost point 0.45 m *beyond* the gate (not the maximum
    clearance point: a door center is a clearance minimum).  Heading follows
    the route tangent, not the robot->target vector.
    """
    p = np.asarray(current_xy, float)
    options = self.config["local_policy"]
    route = np.asarray(self.planner.path(p, final_xy), float)
    if len(route) < 2:
        return False
    seg = np.linalg.norm(np.diff(route, axis=0), axis=1)
    dists = np.r_[0., np.cumsum(seg)]
    total = float(dists[-1])
    clear = np.zeros(len(route), float)
    for i, q in enumerate(route):
        ij = self.map.cells(q)
        if self.map.in_bounds(ij):
            clear[i] = float(self.map.clearance[tuple(ij)])
    # First narrow point ahead within 3 m (door / narrow passage).
    narrow = None
    for i in range(1, len(route) - 1):
        if dists[i] < 0.25:
            continue
        if clear[i] < 0.55 and dists[i] <= 3.0:
            narrow = i
            break
    gate_active = narrow is not None and np.linalg.norm(p - route[narrow]) < 1.5
    if gate_active:
        gate_s = float(dists[narrow])
        target_s = min(total, gate_s + 0.45)
    else:
        target_s = min(total, float(options["lookahead_m"]))
    target = along(route, target_s)
    start = route[0]
    if not (self.map.line_clear(start, target) or self.planner.footprint_line_clear(start, target)):
        candidates = [q for q in route if np.linalg.norm(q - start) <= target_s]
        visible = [q for q in candidates if self.map.line_clear(start, q)]
        if visible:
            target = visible[-1].copy()
        elif self.target is not None:
            # Do not keep an unvalidated along() point; reuse last good target.
            target = np.asarray(self.target, float).copy()
        else:
            target = along(route, min(target_s, 0.45))
    # Heading = local route tangent.
    a = along(route, max(0., target_s - 0.10))
    b = along(route, min(total, target_s + 0.10))
    delta = b - a
    self.target = np.asarray(target, float)
    self.origin = p.copy()
    self.heading = math.atan2(delta[1], delta[0]) if np.linalg.norm(delta) > 1e-6 else 0.
    self.serial += 1
    return True


def run_episode(config, task, mode, horizon, debug=False, sensor_seed=None):
    session = Session(config, 0, seed=sensor_seed, start=tuple(task["start"]), preset_goal=False)
    view = session.scene.render([task["goal"][0], task["goal"][1], task["goal"][2]])
    session.select_goal(perturb_image(view.rgb), view.K, np.array(task["goal"][:2]))
    started = True
    try:
        session.begin()
    except Exception as exc:
        session.finish("failed", f"begin: {type(exc).__name__}: {exc}")
        started = False
    max_pos, max_yaw, trace = 0., 0., []
    if started:
        dt = session.control_period
        while session.status in ("running", "braking") and session.step_index * dt < horizon:
            session.tick()
            tracker = session.navigator.tracker.x
            if tracker is not None:
                plant = session.plant.xyyaw
                pe = float(np.linalg.norm(tracker[:2] - plant[:2]))
                ye = float(abs(wrap(tracker[2] - plant[2])) * 180. / math.pi)
                max_pos, max_yaw = max(max_pos, pe), max(max_yaw, ye)
                trace.append([round(session.step_index * dt, 3),
                              round(float(plant[0]), 3), round(float(plant[1]), 3),
                              round(float(plant[2]), 3),
                              round(float(tracker[0]), 3), round(float(tracker[1]), 3)])
        if session.status in ("running", "braking"):
            session.finish("timeout", f"horizon {horizon:.0f}s")
    estimated, actual = session.goal_distances
    raw_status, raw_reason = session.status, session.reason
    stopping_radius = float(session.navigator.stopping_radius)
    goal_radius = float(config["robot"]["goal_radius_m"])
    reached = raw_status == "reached" and actual is not None
    success_strict = bool(reached and actual <= stopping_radius)
    success = bool(reached and actual <= goal_radius)
    if success:
        status, reason = "reached", None
    elif reached:
        status, reason = "failed", "arrival_outside_goal_radius"
    else:
        status, reason = raw_status, raw_reason
    plant_trace = np.asarray(session.trace, float)
    # Only XY; including yaw in the norm would inflate path length.
    path_len = float(np.linalg.norm(np.diff(plant_trace[:, :2], axis=0), axis=1).sum()) if len(plant_trace) > 1 else 0.
    summary = dict(
        task=task["id"], bin=task["bin"], mode=mode, sensor_seed=sensor_seed,
        status=status, reason=reason, raw_status=raw_status,
        success=success, success_strict=success_strict,
        goal_radius_m=goal_radius, stopping_radius_m=stopping_radius,
        elapsed_s=round(session.step_index * session.control_period, 2),
        planned_m=round(task["geodesic_m"], 2), path_m=round(path_len, 2),
        min_clearance_m=round(task["min_clearance_m"], 3),
        actual_remaining_m=None if actual is None else round(actual, 3),
        estimated_remaining_m=None if estimated is None else round(estimated, 3),
        max_pos_error_m=round(max_pos, 3), max_yaw_error_deg=round(max_yaw, 2),
        visual=dict(session.visual_counts), contact=bool(session.plant.contact),
        fallen=bool(session.plant.fallen),
        start=[round(float(x), 3) for x in task["start"]],
        goal=[round(float(x), 3) for x in task["goal"]])
    if debug:
        summary["trace"] = trace
    del session
    gc.collect()
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    gen.add_argument("--episodes", type=int, default=12)
    gen.add_argument("--seed", type=int, default=7)
    gen.add_argument("--out", type=Path, default=ROOT / "docker" / "eval_tasks.json")
    run = sub.add_parser("run")
    run.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    run.add_argument("--episodes-json", type=Path, default=ROOT / "docker" / "eval_tasks.json")
    run.add_argument("--mode", choices=["baseline", "straight", "door", "straight_door"], default="baseline")
    run.add_argument("--label", default="", help="result label; defaults to --mode")
    run.add_argument("--seeds", default="", help="comma-separated sensor seeds")
    run.add_argument("--limit", type=int, default=0)
    run.add_argument("--horizon", type=float, default=0.)
    run.add_argument("--debug-trace", action="store_true")
    run.add_argument("--resume", action="store_true")
    run.add_argument("--out", type=Path, default=ROOT / "docker" / "eval_results.json")
    args = parser.parse_args(argv)
    config = load_config(args.config)
    if args.command == "generate":
        generate(config, args.episodes, args.seed, args.out)
        return 0
    label = args.label or args.mode
    if args.mode in ("straight", "straight_door"):
        TemporalNavigator.reference = straight_reference
    if args.mode in ("door", "straight_door"):
        VisualGuide.update = door_update
    data = json.loads(args.episodes_json.read_text())
    tasks = data["tasks"][:args.limit] if args.limit else data["tasks"]
    seeds = [None] if not args.seeds else [int(value) for value in args.seeds.split(",")]
    config_hash = hashlib.sha256(args.config.read_bytes()).hexdigest()[:16]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    rows, done = [], set()
    if args.resume and args.out.exists():
        previous = json.loads(args.out.read_text())
        rows = previous.get("rows", [])
        done = {(row.get("task"), row.get("sensor_seed")) for row in rows
                if row.get("status") != "exception"}
    for i, task in enumerate(tasks):
        horizon = args.horizon or min(120., max(45., task["geodesic_m"] / 0.15 + 20.))
        for sensor_seed in seeds:
            if (task["id"], sensor_seed) in done:
                continue
            print(json.dumps(dict(progress=len(rows) + 1, total=len(tasks) * len(seeds),
                                  task=task["id"], mode=label, sensor_seed=sensor_seed,
                                  geodesic=round(task["geodesic_m"], 2))), flush=True)
            try:
                row = run_episode(config, task, label, horizon, debug=args.debug_trace,
                                  sensor_seed=sensor_seed)
            except Exception as exc:
                row = dict(task=task["id"], bin=task["bin"], mode=label,
                           sensor_seed=sensor_seed, status="exception",
                           reason=f"{type(exc).__name__}: {exc}")
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            payload = dict(mode=label, config=str(args.config), config_sha256=config_hash,
                           seeds=seeds, rows=rows)
            save_json(args.out, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
