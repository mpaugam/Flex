"""A synthetic mannequin photo series, for demos, screenshots and end-to-end tests.

No real person: the body is a smooth union of capsules and ellipses, shaded as plaster,
in front of a wall. Each session changes the body a little (a cut, then a lean bulk) and
the camera a little (distance, height, tilt), like a real series shot on a tripod that
moves between sessions. Run:

    python scripts/demo/mannequin.py OUT_DIR [--sessions 12]

It writes OUT_DIR/<slot>/<date>.jpg for the front, back and side slots, and
OUT_DIR/metrics.csv (date, weight, body fat, waist). Needs numpy and Pillow only.
"""

import argparse
import csv
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

W, H = 1000, 1500  # rendered size, portrait like a phone photo
SKIN = np.array([214, 196, 176], float)  # artist's mannequin, light wood
SHORTS = np.array([46, 52, 64], float)
WALL_TOP, WALL_BOTTOM = (
    np.array([226, 224, 219], float),
    np.array([206, 203, 197], float),
)
FLOOR = np.array([164, 152, 138], float)
FLOOR_Y = 1395


# --- Signed distance functions (pixels; negative inside) ---


def capsule(px, py, a, b, ra, rb):
    """A cone-capsule from a to b, radius ra at a and rb at b."""
    ax, ay = a
    bx, by = b
    vx, vy = bx - ax, by - ay
    t = np.clip(((px - ax) * vx + (py - ay) * vy) / (vx * vx + vy * vy), 0, 1)
    dx, dy = px - (ax + t * vx), py - (ay + t * vy)
    return np.hypot(dx, dy) - (ra + (rb - ra) * t)


def ellipse(px, py, c, rx, ry):
    """Approximate distance to an ellipse (good enough near the edge, for shading)."""
    k = np.hypot((px - c[0]) / rx, (py - c[1]) / ry)
    return (k - 1) * min(rx, ry)


def smooth_union(a, b, k=18.0):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


@dataclass
class Body:
    shoulders: float = 1.0  # width factors
    chest: float = 1.0
    waist: float = 1.0
    hips: float = 1.0
    arms: float = 1.0
    legs: float = 1.0
    belly: float = 0.0  # side view: how far the belly comes forward, px


def union(parts, k):
    d = parts[0]
    for part in parts[1:]:
        d = smooth_union(d, part, k)
    return d


def front_body(px, py, b: Body, back: bool):
    """(body, shorts) distance fields of the front or back view."""
    cx = W / 2
    sx = 150 * b.shoulders
    torso = union(
        [
            capsule(px, py, (cx, 262), (cx, 336), 26, 32),  # neck
            capsule(
                px, py, (cx - sx + 28, 392), (cx + sx - 28, 392), 44, 44
            ),  # shoulders
            ellipse(px, py, (cx, 452), 142 * b.chest, 112),  # chest
            ellipse(px, py, (cx, 590), 110 * b.waist, 110),  # waist
            ellipse(px, py, (cx, 715), 132 * b.hips, 96),  # hips
        ],
        42,
    )
    limbs = [ellipse(px, py, (cx, 200), 56, 72)]  # head
    shorts = [ellipse(px, py, (cx, 722), 140 * b.hips, 100)]
    for side in (-1, 1):
        shoulder = (cx + side * sx, 400)
        elbow = (cx + side * (sx + 34), 604)
        wrist = (cx + side * (sx + 48), 792)
        limbs += [
            ellipse(px, py, shoulder, 50 * b.arms, 54),  # deltoid
            capsule(px, py, shoulder, elbow, 40 * b.arms, 31 * b.arms),
            capsule(px, py, elbow, wrist, 31 * b.arms, 23),
            ellipse(px, py, (wrist[0] + side * 4, wrist[1] + 50), 23, 48),  # hand
        ]
        hip = (cx + side * 68 * b.hips, 770)
        knee = (cx + side * 64, 1060)
        ankle = (cx + side * 60, 1345)
        limbs += [
            capsule(px, py, hip, knee, 70 * b.legs, 46 * b.legs),
            capsule(px, py, knee, ankle, 46 * b.legs, 29),
            ellipse(
                px, py, (ankle[0] + side * (0 if back else 10), 1370), 32, 23
            ),  # foot
        ]
        mid = (hip[0] + (knee[0] - hip[0]) * 0.47, hip[1] + (knee[1] - hip[1]) * 0.47)
        shorts.append(capsule(px, py, hip, mid, 74 * b.legs, 64 * b.legs))
    body = smooth_union(torso, union(limbs, 16), 16)
    return body, union(shorts, 20)


def side_body(px, py, b: Body):
    """(body, shorts) of the side view: facing right, the near arm along the body."""
    cx = W / 2
    torso = union(
        [
            capsule(px, py, (cx + 4, 262), (cx - 2, 336), 27, 32),  # neck
            ellipse(px, py, (cx + 2, 450), 84 * b.chest, 116),  # chest depth
            ellipse(
                px, py, (cx + 6 + b.belly * 0.6, 598), 72 * b.waist + b.belly * 0.4, 104
            ),
            ellipse(px, py, (cx - 8, 720), 90 * b.hips, 94),  # glutes
        ],
        48,
    )
    limbs = [
        ellipse(px, py, (cx + 8, 200), 64, 72),  # head
        ellipse(px, py, (cx + 64, 214), 13, 17),  # nose
        capsule(px, py, (cx + 4, 405), (cx + 14, 604), 39 * b.arms, 31 * b.arms),
        capsule(px, py, (cx + 14, 604), (cx + 26, 792), 30 * b.arms, 23),
        ellipse(px, py, (cx + 30, 842), 21, 48),  # hand
        capsule(px, py, (cx - 4, 770), (cx + 8, 1060), 80 * b.legs, 52 * b.legs),
        capsule(px, py, (cx + 8, 1060), (cx - 4, 1345), 52 * b.legs, 31),
        ellipse(px, py, (cx + 24, 1370), 58, 22),  # foot, pointing forward
    ]
    shorts = union(
        [
            ellipse(px, py, (cx - 8, 726), 96 * b.hips, 100),
            capsule(px, py, (cx - 4, 770), (cx + 2, 905), 84 * b.legs, 72 * b.legs),
        ],
        20,
    )
    body = smooth_union(torso, union(limbs, 16), 18)
    return body, shorts


def render(slot: str, body: Body, seed: int) -> Image.Image:
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    if slot == "side":
        d, shorts_d = side_body(x, y, body)
    else:
        d, shorts_d = front_body(x, y, body, slot == "back")

    # Pseudo 3D: height grows with the distance inside the silhouette, lit from the top left.
    depth = np.sqrt(np.clip(-d, 0, None) * 70.0)
    gy, gx = np.gradient(depth)
    normal = np.dstack([-gx, -gy, np.ones_like(depth) * 1.6])
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    light = np.array([-0.45, -0.55, 0.7])
    light /= np.linalg.norm(light)
    lambert = np.clip(normal @ light, 0, 1)
    rim = np.clip(1 - normal[..., 2], 0, 1) ** 2
    shade = 0.42 + 0.62 * lambert - 0.18 * rim

    colour = np.broadcast_to(SKIN, (H, W, 3)).copy()
    # Fitted shorts, not over the hands hanging beside them.
    colour[(shorts_d < 0) & (np.abs(x - W / 2) < 170)] = SHORTS
    figure = colour * shade[..., None]

    # Room: a wall with a soft vertical gradient, a floor, the shadow under the feet.
    t = (y / FLOOR_Y)[..., None]
    room = WALL_TOP * (1 - t) + WALL_BOTTOM * t
    room[y >= FLOOR_Y] = FLOOR
    shadow = Image.new("L", (W, H), 0)
    s = np.zeros((H, W), np.uint8)
    feet = ((x - W / 2) / 190) ** 2 + ((y - 1392) / 26) ** 2 < 1
    s[feet] = 120
    shadow = (
        np.asarray(Image.fromarray(s).filter(ImageFilter.GaussianBlur(18)), float) / 255
    )
    room *= (1 - 0.35 * shadow)[..., None]
    # Contact shadow on the wall, to the right of the body (light from the top left).
    wall_shadow = np.asarray(
        Image.fromarray(((d < 0) * 90).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(28)
        ),
        float,
    )
    wall_shadow = np.roll(wall_shadow, (12, 26), axis=(0, 1)) / 255
    room *= (1 - 0.25 * wall_shadow)[..., None]

    alpha = np.clip(0.5 - d, 0, 1)[..., None]  # one pixel of antialiasing
    image = figure * alpha + room * (1 - alpha)
    rng = np.random.default_rng(seed)
    image += rng.normal(0, 2.2, image.shape)  # a little sensor noise
    return Image.fromarray(np.clip(image, 0, 255).astype(np.uint8))


def camera(image: Image.Image, rng: np.random.Generator) -> Image.Image:
    """Move, scale and tilt a little, as a tripod set up again for each session."""
    scale = rng.uniform(0.94, 1.06)
    angle = rng.uniform(-1.6, 1.6)
    dx, dy = rng.uniform(-45, 45), rng.uniform(-35, 35)
    moved = image.rotate(
        angle,
        resample=Image.Resampling.BICUBIC,
        center=(W / 2, H / 2),
        translate=(dx, dy),
        fillcolor=tuple(int(v) for v in WALL_TOP),
    )
    size = (round(W * scale), round(H * scale))
    big = moved.resize(size, Image.Resampling.LANCZOS)
    left, top = (size[0] - W) // 2, (size[1] - H) // 2
    if scale >= 1:
        return big.crop((left, top, left + W, top + H))
    canvas = Image.new("RGB", (W, H), tuple(int(v) for v in WALL_TOP))
    canvas.paste(big, (-left, -top))
    return canvas


def series(sessions: int):
    """(day, body, weight kg, body fat %, waist cm): eight weeks of cut, then a lean bulk."""
    start = date(2025, 11, 2)
    out = []
    for i in range(sessions):
        p = i / max(1, sessions - 1)
        cut = min(1.0, p / 0.55)  # 0 -> 1 over the cut
        bulk = max(0.0, (p - 0.55) / 0.45)  # 0 -> 1 over the bulk
        waist = 1.16 - 0.24 * cut + 0.03 * bulk
        body = Body(
            shoulders=1.0 + 0.05 * bulk,
            chest=1.04 - 0.05 * cut + 0.07 * bulk,
            waist=waist,
            hips=1.04 - 0.06 * cut + 0.02 * bulk,
            arms=1.02 - 0.03 * cut + 0.09 * bulk,
            legs=1.02 - 0.03 * cut + 0.05 * bulk,
            belly=26 * (1 - cut) + 4 * bulk,
        )
        weight = 86.0 - 8.5 * cut + 3.2 * bulk
        fat = 22.0 - 9.0 * cut + 1.2 * bulk
        out.append(
            (
                start + timedelta(days=round(i * 365 / sessions)),
                body,
                weight,
                fat,
                98 * waist / 1.16,
            )
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--sessions", type=int, default=12)
    args = parser.parse_args()
    rng = np.random.default_rng(7)
    rows = []
    for i, (day, body, weight, fat, waist) in enumerate(series(args.sessions)):
        for slot in ("front", "back", "side"):
            folder = args.out / slot
            folder.mkdir(parents=True, exist_ok=True)
            image = camera(render(slot, body, seed=i * 3), rng)
            image.save(folder / f"{day.isoformat()}.jpg", quality=90)
        rows.append([day.isoformat(), f"{weight:.1f}", f"{fat:.1f}", f"{waist:.1f}"])
        print(day, f"{weight:.1f} kg", flush=True)
    with (args.out / "metrics.csv").open("w", newline="\n", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["date", "weight_kg", "body_fat_pct", "waist_cm"])
        writer.writerows(rows)


if __name__ == "__main__":
    main()
