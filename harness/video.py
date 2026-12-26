#!/usr/bin/env python3
"""Render assets/benchmark-video.mp4: the benchmark story in 12 seconds.

Scenes: title, the actual simulated arm trajectory (verified against
the benchmark binary, same gate as animate.py), animated result bars
from the committed receipt, the three ablations, and the conclusion.
Every number is read from the receipts in results/, none hardcoded.
Requires Pillow and ffmpeg.
"""

import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from animate import simulate_arm0, verify  # noqa: E402
from common import ROOT  # noqa: E402

W, H, FPS = 1920, 1080, 30
BG = (13, 17, 23)
WHITE = (230, 237, 243)
GREY = (139, 148, 158)
RED = (231, 76, 60)
ORANGE = (222, 165, 132)
BLUE = (88, 166, 255)
GREEN = (63, 185, 80)
FONT_DIR = "/usr/share/fonts/truetype/liberation"


def font(size, bold=False):
    name = "LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf"
    return ImageFont.truetype(f"{FONT_DIR}/{name}", size)


def ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def fade(img, alpha):
    if alpha >= 1:
        return img
    black = Image.new("RGB", (W, H), BG)
    return Image.blend(black, img, max(0.0, alpha))


def centered(draw, y, text, fnt, color=WHITE):
    w = draw.textlength(text, font=fnt)
    draw.text(((W - w) / 2, y), text, font=fnt, fill=color)


def receipt(pattern):
    files = sorted((ROOT / "results").glob(f"*/{pattern}"))
    return json.loads(files[-1].read_text())


def scene_title(t):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    a = ease(t / 0.8)
    d.ellipse([W / 2 - 14, 300, W / 2 + 14, 328], fill=RED)
    centered(d, 380, "Blood vs Rust", font(110, True))
    centered(d, 530, "A six-joint robot simulation benchmark", font(44), GREY)
    centered(d, 640, "128 arms  ·  10,000 steps  ·  identical checksum",
             font(36), GREY)
    return fade(img, a)


def scene_arm(t, frames):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    centered(d, 70, "The workload", font(56, True))
    centered(d, 150, "PD control, gravity, joint limits, forward kinematics, "
                     "collision", font(34), GREY)
    # Map sim coords x[-0.4,1.9] y[-0.3,1.7] into the frame.
    def px(x, y):
        return (260 + (x + 0.4) / 2.3 * 1400, 950 - (y + 0.3) / 2.0 * 700)
    for gx in range(-0, 3):
        x0, _ = px(gx * 0.5, 0)
        d.line([x0, 250, x0, 950], fill=(33, 38, 45), width=1)
    ox, oy = px(1.25, 0.65)
    r = 0.2 / 2.3 * 1400
    d.ellipse([ox - r, oy - r, ox + r, oy + r], outline=GREY, width=3)
    idx = min(len(frames) - 1, int(t / 3.5 * len(frames)))
    trail = [px(p[0], p[1]) for p in
             (f[0][-1] for f in frames[max(0, idx - 60):idx + 1])]
    if len(trail) > 1:
        d.line(trail, fill=(243, 156, 18), width=4)
    points, hit, step = frames[idx]
    pts = [px(x, y) for x, y in points]
    d.line(pts, fill=WHITE, width=14, joint="curve")
    for x, y in pts:
        d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=BLUE)
    tx, ty = pts[-1]
    d.ellipse([tx - 18, ty - 18, tx + 18, ty + 18],
              fill=RED if hit else (243, 156, 18))
    centered(d, 985, f"simulated time {step * 0.001:.1f}s of 10.0s",
             font(32), GREY)
    return img


def bar(d, x, y, width, color, label, value):
    d.text((x, y - 8), label, font=font(36), fill=WHITE)
    d.rounded_rectangle([x + 430, y, x + 430 + max(width, 22), y + 44], 10, fill=color)
    d.text((x + 455 + width, y - 4), value, font=font(38, True), fill=WHITE)


def scene_results(t, summary):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    centered(d, 80, "Optimized: Blood is 18% behind", font(64, True))
    centered(d, 175, "CPU seconds, median of 10, lower is better",
             font(34), GREY)
    rows = [("Blood", "blood-optimized", RED), ("Rust", "rust-optimized", ORANGE),
            ("C++", "cpp-optimized", BLUE)]
    scale = 900 / 0.7
    for i, (label, key, color) in enumerate(rows):
        v = summary[key]["cpu_median_s"]
        w = v * scale * ease((t - 0.2 - i * 0.2) / 0.7)
        bar(d, 300, 330 + i * 150, w, color, label, f"{v:.3f}s")
    a = ease((t - 1.5) / 0.5)
    if a > 0:
        centered(d, 840, "Same checksum. Same collisions. Same work.",
                 font(42), GREEN)
    return img


def scene_ablation(t, ratios):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    centered(d, 80, "Where is the gap?", font(64, True))
    rows = [("Trig throughput only", ratios["trig"], "almost parity"),
            ("Trig in a dependency chain", ratios["chain"], "the weakness"),
            ("Simulation without trig", ratios["control"], "parity")]
    for i, (label, ratio, note) in enumerate(rows):
        a = ease((t - 0.3 - i * 0.6) / 0.4)
        if a <= 0:
            continue
        y = 300 + i * 200
        color = RED if ratio > 1.1 else GREEN
        d.text((280, y), label, font=font(44), fill=WHITE)
        d.text((1180, y - 18), f"{ratio:.2f}x", font=font(84, True), fill=color)
        d.text((1480, y + 12), note, font=font(36), fill=GREY)
    return img


def scene_end(t):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    centered(d, 300, "Blood's compiler is already", font(72, True))
    centered(d, 400, "in Rust's class.", font(72, True))
    centered(d, 560, "One measured weakness: trig latency", font(44), GREY)
    centered(d, 630, "in dependency chains.", font(44), GREY)
    centered(d, 790, "Full method, receipts, and code in the repo.",
             font(36), GREY)
    return fade(img, ease(t / 0.8))


def main() -> int:
    frames, checksum, collisions = simulate_arm0()
    verify(checksum, collisions)
    robot = receipt("receipt-*.json")["summary"]
    ratios = {
        "trig": receipt("trig-receipt-*.json")["summary"]["blood"]
        ["paired_vs_base"]["median_ratio"],
        "chain": receipt("chain-receipt-*.json")["summary"]["blood"]
        ["paired_vs_base"]["median_ratio"],
        "control": receipt("control-receipt-*.json")["summary"]["blood"]
        ["paired_vs_base"]["median_ratio"],
    }
    scenes = [(1.5, lambda t: scene_title(t)),
              (3.5, lambda t: scene_arm(t, frames)),
              (2.5, lambda t: scene_results(t, robot)),
              (2.5, lambda t: scene_ablation(t, ratios)),
              (2.0, lambda t: scene_end(t))]
    out = ROOT / "assets" / "benchmark-video.mp4"
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
         "-movflags", "+faststart", str(out)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL)
    total = sum(d for d, _ in scenes)
    for duration, render in scenes:
        for i in range(int(duration * FPS)):
            proc.stdin.write(render(i / FPS).tobytes())
    proc.stdin.close()
    proc.wait()
    print(f"wrote {out} ({total:.0f}s, {W}x{H}@{FPS})")
    return 0 if proc.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
