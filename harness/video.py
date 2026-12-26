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


def scene_hook(t, frames):
    """Arm on the left, only the facts a viewer needs on the right."""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    def px(x, y):
        return (120 + (x + 0.4) / 2.3 * 820, 900 - (y + 0.3) / 2.0 * 720)
    ox, oy = px(1.25, 0.65)
    r = 0.2 / 2.3 * 820
    d.ellipse([ox - r, oy - r, ox + r, oy + r], outline=GREY, width=3)
    idx = min(len(frames) - 1, int(t / 3.0 * len(frames)))
    trail = [px(f[0][-1][0], f[0][-1][1])
             for f in frames[max(0, idx - 60):idx + 1]]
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
    x = 1080
    d.text((x, 300), "Blood vs Rust", font=font(84, True), fill=WHITE)
    d.text((x, 420), "6-joint robot arm simulation", font=font(40), fill=GREY)
    d.text((x, 500), "128 arms x 10,000 steps", font=font(40), fill=GREY)
    d.text((x, 580), "Identical checksum in Blood,", font=font(40), fill=GREY)
    d.text((x, 640), "Rust, and C++", font=font(40), fill=GREY)
    return img


def scene_graph(t, summary):
    """The full benchmark graph: naive and optimized, all languages."""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((140, 60), "Robot simulation, CPU seconds (median of 10)",
           font=font(52, True), fill=WHITE)
    d.text((140, 135), "Lower is better. Same checksum everywhere.",
           font=font(34), fill=GREY)
    rows = [("Blood naive", "blood-naive", RED),
            ("Rust naive", "rust-naive", ORANGE),
            ("C++ naive", "cpp-naive", BLUE),
            ("Blood optimized", "blood-optimized", RED),
            ("Rust optimized", "rust-optimized", ORANGE),
            ("C++ optimized", "cpp-optimized", BLUE)]
    base_y, top_y = 920, 240
    scale = (base_y - top_y) / 0.9
    for grid in (0.0, 0.3, 0.6, 0.9):
        y = base_y - grid * scale
        d.line([140, y, 1780, y], fill=(33, 38, 45), width=1)
        d.text((70, y - 16), f"{grid:.1f}", font=font(28), fill=GREY)
    slot = 1640 / 6
    for i, (label, key, color) in enumerate(rows):
        v = summary[key]["cpu_median_s"]
        h = v * scale * ease((t - i * 0.15) / 0.8)
        x = 170 + i * slot + (50 if i >= 3 else 0)
        d.rounded_rectangle([x, base_y - max(h, 18), x + 170, base_y], 8, fill=color)
        d.text((x + 10, base_y - h - 55), f"{v:.2f}s",
               font=font(36, True), fill=WHITE)
        words = label.split()
        d.text((x, base_y + 22), words[0], font=font(34), fill=WHITE)
        d.text((x, base_y + 66), words[1], font=font(30), fill=GREY)
    for i, rust in ((0, "rust-naive"), (3, "rust-optimized")):
        key = rows[i][1]
        ratio = summary[key]["cpu_median_s"] / summary[rust]["cpu_median_s"]
        x = 170 + i * slot + (50 if i >= 3 else 0)
        if t > 1.4:
            d.text((x, 195), f"{ratio:.2f}x Rust", font=font(38, True),
                   fill=RED)
    return img


def scene_ablation(t, ratios):
    """Ratio graph with a parity line: the diagnosis in one picture."""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((140, 60), "Why? Three ablations, Blood vs Rust ratio",
           font=font(52, True), fill=WHITE)
    rows = [("Trig throughput", ratios["trig"]),
            ("Trig in dependency chain", ratios["chain"]),
            ("Simulation without trig", ratios["control"])]
    x0, scale = 760, 540  # bar length = ratio * scale, from zero
    parity_x = x0 + scale
    d.line([parity_x, 220, parity_x, 900], fill=GREY, width=2)
    d.text((parity_x - 90, 915), "1.00x parity", font=font(30), fill=GREY)
    for i, (label, ratio) in enumerate(rows):
        y = 300 + i * 210
        a = ease((t - i * 0.5) / 0.7)
        w = ratio * scale * a
        color = RED if ratio > 1.1 else GREEN
        d.text((140, y + 8), label, font=font(40), fill=WHITE)
        d.rounded_rectangle([x0, y, x0 + max(w, 22), y + 64], 10, fill=color)
        d.text((x0 + w + 30, y + 4), f"{ratio:.2f}x",
               font=font(52, True), fill=color)
    return img


def scene_end(t):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    centered(d, 380, "Compiler at parity. Trig latency is the gap.",
             font(60, True))
    centered(d, 520, "Method, receipts, and code in the repo.",
             font(40), GREY)
    return fade(img, ease(t / 0.5))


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
    scenes = [(3.0, lambda t: scene_hook(t, frames)),
              (4.0, lambda t: scene_graph(t, robot)),
              (3.0, lambda t: scene_ablation(t, ratios)),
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
