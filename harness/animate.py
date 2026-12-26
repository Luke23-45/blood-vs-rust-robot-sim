#!/usr/bin/env python3
"""Render the robot arm animation from the actual simulated trajectory.

Replicates the optimized simulation (SPEC.md) for one arm in Python,
verifies its checksum against the built Rust binary for arms=1, and only
then renders. The animation is therefore evidence, not decoration: if
the Python replica drifted from the benchmark code, this script fails
instead of producing a pretty lie.

Outputs assets/robot-arm.gif and assets/robot-arm.png (first frame).
Requires matplotlib and Pillow (requirements.txt).
"""

import math
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BIN_DIR, ROOT  # noqa: E402

DT = 0.001
GRAVITY, KP, KD, DAMPING, JOINT_LIMIT = 9.81, 38.0, 4.5, 0.18, 2.6
OBSTACLE_X, OBSTACLE_Y, OBSTACLE_R2 = 1.25, 0.65, 0.04
LINK = [0.40, 0.35, 0.30, 0.22, 0.16, 0.10]
MASS = [2.40, 1.90, 1.45, 0.95, 0.60, 0.35]
INERTIA = [0.42, 0.31, 0.22, 0.13, 0.07, 0.03]
AMP = [0.90, 0.75, 0.65, 0.55, 0.45, 0.35]
FREQ = [0.70, 0.90, 1.10, 1.35, 1.60, 1.90]
STEPS = 10000
FRAME_EVERY = 40  # 250 frames, 10 simulated seconds


def simulate_arm0():
    """Return (frames, checksum, collisions) for arm 0, optimized order."""
    q = [((0 * 7 + j * 13) % 17 - 8) * 0.01 for j in range(6)]
    qd = [0.0] * 6
    acc = 0.0
    collisions = 0
    frames = []
    for step in range(STEPS):
        t = step * DT
        cumulative = 0.0
        x = y = 0.0
        points = [(0.0, 0.0)]
        for j in range(6):
            angle = FREQ[j] * t + 0.0 + j * 0.7
            target = AMP[j] * math.sin(angle)
            target_vel = AMP[j] * FREQ[j] * math.cos(angle)
            err = target - q[j]
            torque = (KP * err + KD * (target_vel - qd[j])
                      - GRAVITY * MASS[j] * LINK[j] * 0.5
                      * math.cos(cumulative + q[j])
                      - DAMPING * qd[j])
            qd[j] = qd[j] + (torque / INERTIA[j]) * DT
            q[j] = q[j] + qd[j] * DT
            if q[j] > JOINT_LIMIT:
                q[j] = JOINT_LIMIT
                qd[j] = 0.0
            if q[j] < -JOINT_LIMIT:
                q[j] = -JOINT_LIMIT
                qd[j] = 0.0
            cumulative = cumulative + q[j]
            x = x + LINK[j] * math.cos(cumulative)
            y = y + LINK[j] * math.sin(cumulative)
            points.append((x, y))
        dx, dy = x - OBSTACLE_X, y - OBSTACLE_Y
        hit = dx * dx + dy * dy < OBSTACLE_R2
        if hit:
            collisions += 1
        acc = acc + x * 1.0000001 + y * 0.9999999
        if step % FRAME_EVERY == 0:
            frames.append((points, hit, step))
    return frames, int(acc * 1000000.0), collisions


def verify(checksum: int, collisions: int) -> None:
    binary = BIN_DIR / "robot-rust-optimized"
    if not binary.exists():
        raise SystemExit("missing build/robot-rust-optimized; run make build")
    out = subprocess.run([str(binary), "1", str(STEPS)],
                         capture_output=True, text=True, timeout=60)
    expected = (f"arms=1 steps={STEPS} checksum={checksum} "
                f"collisions={collisions}")
    if out.stdout.strip() != expected:
        raise SystemExit(
            f"trajectory replica drifted from benchmark code:\n"
            f"  python: {expected}\n  binary: {out.stdout.strip()}")
    print(f"trajectory verified against binary: {expected}")


def render(frames) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.animation import FuncAnimation, PillowWriter
    from matplotlib.patches import Circle

    fig, ax = plt.subplots(figsize=(8, 5.2), dpi=150)
    fig.patch.set_facecolor("#0d1117")
    ax.set_facecolor("#0d1117")
    ax.set_xlim(-1.25, 1.85)
    ax.set_ylim(-1.15, 1.35)
    ax.set_aspect("equal")
    ax.axis("off")
    for gx in range(-2, 4):
        ax.plot([gx * 0.5, gx * 0.5], [-1.15, 1.35],
                color="#21262d", linewidth=0.7, zorder=0)
    for gy in range(-2, 4):
        ax.plot([-1.25, 1.85], [gy * 0.5, gy * 0.5],
                color="#21262d", linewidth=0.7, zorder=0)
    ax.plot([-1.25, 1.85], [0, 0], color="#30363d", linewidth=1.2)
    ax.add_patch(Circle((OBSTACLE_X, OBSTACLE_Y), math.sqrt(OBSTACLE_R2),
                        facecolor="#e74c3c", alpha=0.25,
                        edgecolor="#e74c3c", linewidth=1.5))
    ax.text(OBSTACLE_X, OBSTACLE_Y + 0.28, "obstacle", color="#e74c3c",
            ha="center", fontsize=10)
    trail_x, trail_y = [], []
    trail, = ax.plot([], [], color="#f39c12", alpha=0.55, linewidth=1.6)
    arm_line, = ax.plot([], [], color="#e6edf3", linewidth=7,
                        solid_capstyle="round", zorder=3)
    joints, = ax.plot([], [], "o", color="#58a6ff", markersize=7, zorder=4)
    tip, = ax.plot([], [], "o", color="#f39c12", markersize=9, zorder=5)
    ax.plot([0], [0], "s", color="#8b949e", markersize=10, zorder=4)
    title = ax.set_title("", color="white", fontsize=13, weight="bold",
                         loc="left")
    fig.text(0.04, 0.03,
             "Actual simulated trajectory (arm 0 of 128), verified "
             "against the benchmark binary checksum",
             color="#8b949e", fontsize=9)

    def update(frame):
        points, hit, step = frame
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        trail_x.append(xs[-1])
        trail_y.append(ys[-1])
        if len(trail_x) > 90:
            trail_x.pop(0)
            trail_y.pop(0)
        arm_line.set_data(xs, ys)
        joints.set_data(xs, ys)
        tip.set_data([xs[-1]], [ys[-1]])
        tip.set_color("#e74c3c" if hit else "#f39c12")
        trail.set_data(trail_x, trail_y)
        title.set_text(
            f"6-joint robot arm in Blood vs Rust   t = {step * DT:.1f}s")
        return arm_line, joints, tip, trail, title

    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    # Static first frame: mid-pose, for places GIFs do not animate.
    update(frames[len(frames) // 3])
    fig.savefig(assets / "robot-arm.png",
                facecolor=fig.get_facecolor(), bbox_inches="tight")
    trail_x.clear()
    trail_y.clear()
    animation = FuncAnimation(fig, update, frames=frames, interval=40,
                              blit=False, repeat=True)
    animation.save(assets / "robot-arm.gif", writer=PillowWriter(fps=25))
    print(f"Wrote {assets / 'robot-arm.gif'} and "
          f"{assets / 'robot-arm.png'}")


def main() -> int:
    frames, checksum, collisions = simulate_arm0()
    verify(checksum, collisions)
    render(frames)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
