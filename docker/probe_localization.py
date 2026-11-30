"""Reproduce the documented long-range localization failures.

The shipped simulator blurs the camera image while the robot turns, then
fuses that pose with odometry. This script measures how far the estimated
camera pose moves from the pose that actually rendered the picture.
"""
import json
import math
import time
import traceback

import numpy as np

from go2_gs_image_nav.configuration import load_config
from go2_gs_image_nav.geometry import inverse, pose, wrap
from go2_gs_image_nav.goal import load_goal
from go2_gs_image_nav.gsnav.live_sim import INDOOR_START, Session
from go2_gs_image_nav.gsnav.sim_sensors import FieldSensors
from go2_gs_image_nav.navigator import PoseTracker
from go2_gs_image_nav.rgbd import RGBDFrame

ROOT = "/workspace/go2_gs_image_nav"
OUT = ROOT + "/docker/probe_results.json"


def emit(event, **fields):
    row = dict(event=event, **fields)
    print(json.dumps(row, ensure_ascii=False), flush=True)
    return row


def body_of(T_camera, mount):
    base = T_camera @ inverse(mount)
    return np.array([base[0, 3], base[1, 3], math.atan2(base[1, 0], base[0, 0])])


def pose_error(estimate, true_xyyaw, mount):
    est = body_of(estimate.T_navigation_camera, mount)
    true = np.asarray(true_xyyaw, float)
    return dict(
        pos_m=float(np.hypot(*(est[:2] - true[:2]))),
        yaw_deg=float(abs(wrap(est[2] - true[2])) * 180 / math.pi),
        method=getattr(estimate, "method", "sparse_pnp"),
        photo=None if getattr(estimate, "photometric_mae", None) is None else float(estimate.photometric_mae),
        pos_sigma_m=float(getattr(estimate, "position_sigma_m", 0.05)),
    )


def accept_against_truth(estimate, true_xyyaw, mount, odom):
    tracker = PoseTracker(mount)
    tracker.predict(odom, "probe")
    tracker.x = np.asarray(true_xyyaw, float).copy()
    tracker.P = np.diag([0.08 ** 2, 0.08 ** 2, 0.05 ** 2])
    tracker.last_odometry = np.asarray(odom, float).copy()
    tracker.epoch = "probe"
    return bool(tracker.correct(estimate, odom, "probe"))


def frame_from(rgb, depth, valid, K, mount, odom, name):
    return RGBDFrame(name, 0.0, rgb, depth, valid, K, mount, odom, "probe", {})


def blurred(scene, profile, xyyaw, yaw_rate, interval, seed):
    sensors = FieldSensors(scene.K, profile, seed)
    previous = np.array([xyyaw[0], xyyaw[1], wrap(xyyaw[2] - yaw_rate * interval)])
    sensors.reset(previous)
    base = pose(*xyyaw, z=scene.config["camera"]["body_height_m"])
    # Live capture renders with the sensor intrinsics, including the one-pixel crop.
    view = scene.renderer.render(base @ scene.mount, sensors.K, *scene.size)
    rgb, depth, valid, odom = sensors.observe(view, base, np.asarray(xyyaw, float), interval)
    blur_px = min(15, max(1, round(sensors.K[0, 0] * abs(yaw_rate) / 30.0)))
    return rgb, depth, valid, odom, int(blur_px), sensors.K


def main():
    started = time.perf_counter()
    config = load_config(ROOT + "/config/baseline.json")
    emit("loading")
    session = Session(config, 0, start=INDOOR_START)
    scene, nav = session.scene, session.navigator
    mount = scene.mount
    interval = session.sensor_interval * session.control_period
    profile = dict(config["gsnav"]["sim2real"])
    rows = []

    def save():
        (ROOT + "/docker/probe_results.json")
        with open(OUT, "w", encoding="utf-8") as handle:
            json.dump(dict(elapsed_s=time.perf_counter() - started, rows=rows), handle, ensure_ascii=False, indent=2)

    # Real course photos have calibration, not a ground-truth pose.
    for name in ("humanoid", "doorway"):
        path = f"{ROOT}/assets/examples/{name}/goal.png"
        try:
            rgb, K = load_goal(path)
            t0 = time.perf_counter()
            estimate = nav.database.localize_goal(rgb, K)
            body = body_of(estimate.T_navigation_camera, mount)
            row = emit(
                "real_photo", name=name, seconds=round(time.perf_counter() - t0, 2),
                xy=[round(float(body[0]), 3), round(float(body[1]), 3)],
                yaw_deg=round(float(body[2] * 180 / math.pi), 2),
                method=getattr(estimate, "method", "sparse_pnp"),
                photo=None if getattr(estimate, "photometric_mae", None) is None else round(float(estimate.photometric_mae), 4),
                pos_sigma_m=round(float(getattr(estimate, "position_sigma_m", 0.05)), 3),
            )
        except Exception as error:
            row = emit("real_photo", name=name, error=str(error))
        rows.append(row)
        save()

    tasks = scene.tasks(config["gsnav"]["sampling"]["validation_seed"], 3)
    for task in tasks:
        truth = np.asarray(task["goal"], float)
        view = scene.render(truth)
        from go2_gs_image_nav.gsnav.scene import perturb_image
        photo = perturb_image(view.rgb)
        t0 = time.perf_counter()
        try:
            estimate = nav.database.localize_goal(photo, view.K)
            error = pose_error(estimate, truth, mount)
            error.update(event="synthetic_goal_photo", geodesic_m=round(task["geodesic_m"], 2),
                         seconds=round(time.perf_counter() - t0, 2))
            row = emit(**error)
        except Exception as exc:
            row = emit("synthetic_goal_photo", geodesic_m=round(task["geodesic_m"], 2), error=str(exc))
        rows.append(row)
        save()

    # Tracking while turning. The prior is the true pose, so a miss is the
    # image itself, not an already-wrong odometry guess.
    poses = [np.asarray(task["start"], float) for task in tasks]
    poses.append(np.asarray(INDOOR_START, float))
    for yaw_rate in (0.0, 0.5, 1.0):
        for index, truth in enumerate(poses):
            try:
                rgb, depth, valid, odom, blur_px, K = blurred(
                    scene, profile, truth, yaw_rate, interval, seed=20 + index)
                prior = pose(*truth, z=config["camera"]["body_height_m"]) @ mount
                t0 = time.perf_counter()
                estimate = nav.database.localize_frame(
                    frame_from(rgb, depth, valid, K, mount, odom, f"turn-{index}"), prior=prior)
                error = pose_error(estimate, truth, mount)
                error.update(
                    event="turn_blur", yaw_rate=yaw_rate, blur_px=blur_px,
                    accepted=accept_against_truth(estimate, truth, mount, odom),
                    seconds=round(time.perf_counter() - t0, 2))
                row = emit(**error)
            except Exception as exc:
                row = emit("turn_blur", yaw_rate=yaw_rate, error=type(exc).__name__ + ": " + str(exc))
            rows.append(row)
            save()

    # Stronger image noise than the shipped 0.004, still at zero turn rate.
    truth = poses[0]
    for sigma in (0.004, 0.02, 0.08):
        noisy = dict(profile, rgb_noise=sigma)
        try:
            rgb, depth, valid, odom, _, K = blurred(scene, noisy, truth, 0.0, interval, seed=7)
            prior = pose(*truth, z=config["camera"]["body_height_m"]) @ mount
            estimate = nav.database.localize_frame(
                frame_from(rgb, depth, valid, K, mount, odom, "noise"), prior=prior)
            error = pose_error(estimate, truth, mount)
            error.update(event="rgb_noise", sigma=sigma,
                         accepted=accept_against_truth(estimate, truth, mount, odom))
            row = emit(**error)
        except Exception as exc:
            row = emit("rgb_noise", sigma=sigma, error=str(exc))
        rows.append(row)
        save()

    # Closed-loop Go2 run toward a far free cell. This is the documented
    # long-range case: blur, depth loss and odometry drift stay enabled.
    world = scene.map.world(scene.cells)
    order = np.argsort(np.linalg.norm(world - np.asarray(INDOOR_START[:2]), axis=1))
    route = None
    for index in order[::-1][:40]:
        try:
            candidate = scene.planner.path(INDOOR_START[:2], world[index])
        except Exception:
            continue
        length = float(np.linalg.norm(np.diff(candidate, axis=0), axis=1).sum())
        if route is None or length > route[0]:
            route = (length, world[index], candidate)
        if length >= 8.0:
            break
    length, goal_xy, _ = route
    direction = goal_xy - np.asarray(INDOOR_START[:2])
    goal_yaw = float(math.atan2(direction[1], direction[0]))
    goal_pose = np.array([goal_xy[0], goal_xy[1], goal_yaw])
    view = scene.render(goal_pose)
    from go2_gs_image_nav.gsnav.scene import perturb_image
    session.select_goal(perturb_image(view.rgb), view.K, goal_xy)
    nav.tracker.reset()
    try:
        session.begin()
        goal_error = pose_error(nav.goal.localization, goal_pose, mount)
    except Exception as exc:
        emit("closed_loop", error="begin failed: " + str(exc))
        save()
        return
    emit("closed_loop_goal", geodesic_m=round(length, 2), **goal_error)
    horizon = 25.0
    trace = []
    while session.status in ("running", "braking") and session.step_index * session.control_period < horizon:
        before = dict(session.visual_counts)
        session.tick()
        if session.visual_counts != before:
            tracked = nav.tracker.x
            actual = session.plant.xyyaw
            trace.append(dict(
                t=round(session.step_index * session.control_period, 2),
                counts=dict(session.visual_counts),
                issue=session.visual_issue,
                pos_error_m=None if tracked is None else round(float(np.hypot(*(tracked[:2] - actual[:2]))), 3),
                yaw_error_deg=None if tracked is None else round(float(abs(wrap(tracked[2] - actual[2])) * 180 / math.pi), 2),
                actual_remaining_m=round(float(np.linalg.norm(actual[:2] - goal_xy)), 3),
            ))
    summary = emit(
        "closed_loop", status=session.status, reason=session.reason,
        elapsed_s=round(session.step_index * session.control_period, 2),
        counts=dict(session.visual_counts),
        fallen=bool(session.plant.fallen),
        max_pos_error_m=None if not trace else max(item["pos_error_m"] or 0 for item in trace),
        final=None if not trace else trace[-1],
        geodesic_m=round(length, 2),
    )
    rows.append(dict(summary, trace=trace))
    save()
    emit("done", elapsed_s=round(time.perf_counter() - started, 1))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        raise
