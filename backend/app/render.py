"""Server-side rendering of aligned photos: before/after images, timelapse frames, and the
face blur used by every export and share link.

Each frame is resampled once, from the full variant, with the same matrix the viewer uses.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app import storage
from app.alignment.geometry import (
    canonical_to_pixel,
    compose,
    invert,
    pillow_affine_data,
    pixel_to_canonical,
    scaling,
    translation,
)
from app.models import Photo

FACE_POINTS = ("head", "nose", "left_eye", "right_eye", "left_ear", "right_ear")
MIN_SCORE = 0.3
STAGE = (246, 247, 248)


class BlurUnavailable(Exception):
    """The face cannot be located (no landmarks at all): refuse rather than risk it."""


def face_box(landmarks: dict | None, width: int, height: int) -> tuple[int, int, int, int] | None:
    """Pixel box covering the face, generously (more upward, for forehead and hair).

    From the confident face points when there are two; else estimated above the neck and
    shoulders; else around any face point inside the image, even an unsure one (blurring a
    bit too much is harmless, missing a face is not). None only when nothing places the face
    inside the frame. Raises BlurUnavailable when there are no landmarks at all."""
    if not landmarks:
        raise BlurUnavailable("No body detected in this photo, so its face cannot be blurred.")
    points = landmarks["points"]

    def pixel(name: str) -> tuple[float, float]:
        return points[name][0] * width, points[name][1] * height

    confident = [pixel(n) for n in FACE_POINTS if n in points and points[n][2] >= MIN_SCORE]
    if len(confident) >= 2:
        xs, ys = [p[0] for p in confident], [p[1] for p in confident]
        # Face size from the ear span or eye-to-nose distance, whichever is larger.
        size = max(max(xs) - min(xs), (max(ys) - min(ys)) * 1.5, height * 0.04)
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        return _clip(cx - size, cy - 1.3 * size, cx + size, cy + 1.2 * size, width, height)

    shoulders = [
        pixel(n)
        for n in ("left_shoulder", "right_shoulder")
        if points.get(n, [0, 0, 0])[2] >= MIN_SCORE
    ]
    if len(shoulders) == 2:
        span = max(abs(shoulders[0][0] - shoulders[1][0]), height * 0.06)
        cx = (shoulders[0][0] + shoulders[1][0]) / 2
        neck_y = (shoulders[0][1] + shoulders[1][1]) / 2
        # The head sits about one shoulder span above the shoulder line.
        return _clip(cx - span, neck_y - 1.6 * span, cx + span, neck_y, width, height)

    inside = [
        (x, y)
        for x, y in (pixel(n) for n in FACE_POINTS if n in points)
        if 0 <= x < width and 0 <= y < height
    ]
    if inside:
        size = height * 0.08
        xs, ys = [p[0] for p in inside], [p[1] for p in inside]
        return _clip(
            min(xs) - size, min(ys) - 1.3 * size, max(xs) + size, max(ys) + size, width, height
        )
    return None


def _clip(left, top, right, bottom, width, height) -> tuple[int, int, int, int] | None:
    box = (max(0, int(left)), max(0, int(top)), min(width, int(right)), min(height, int(bottom)))
    return box if box[2] > box[0] and box[3] > box[1] else None


def blur_face(image: Image.Image, landmarks: dict | None) -> Image.Image:
    box = face_box(landmarks, image.width, image.height)
    if box is None:
        return image
    image = image.copy()
    region = image.crop(box)
    w, h = region.size
    # About 6 blocks across a box twice the face's width (3 across the face itself), then a
    # strong blur: at this size even a familiar face is not recognisable.
    blocks_x = 6
    blocks_y = max(1, round(blocks_x * h / w))
    small = region.resize((blocks_x, blocks_y), Image.Resampling.BOX)
    region = small.resize((w, h), Image.Resampling.NEAREST).filter(ImageFilter.GaussianBlur(w / 12))
    image.paste(region, box)
    return image


@dataclass(frozen=True)
class Look:
    """How exported photos look, as chosen in the viewer: face blur (privacy), background
    blur (the room), colours evened to the common target. Off by default."""

    blur_face: bool = False
    blur_background: bool = False
    even_colours: bool = False


BACKGROUND_BLUR = 0.014  # radius, fraction of the image height (same as the viewer)


def apply_gains(image: Image.Image, gains: list[float] | None) -> Image.Image:
    """Per-channel multipliers (app.colour.gains), as the viewer's colour matrix does."""
    if not gains:
        return image
    bands = [
        band.point(lambda v, g=g: min(255, round(v * g)))
        for band, g in zip(image.split(), gains, strict=True)
    ]
    return Image.merge("RGB", bands)


def blur_background(image: Image.Image, mask: Image.Image) -> Image.Image:
    """The person sharp (mask white), everything else blurred."""
    mask = mask.convert("L").resize(image.size, Image.Resampling.BILINEAR)
    blurred = image.filter(ImageFilter.GaussianBlur(BACKGROUND_BLUR * image.height))
    return Image.composite(image, blurred, mask)


def styled(
    image: Image.Image,
    landmarks: dict | None,
    look: Look,
    gains: list[float] | None,
    mask: Image.Image | None,
) -> Image.Image:
    """Colours first (as the camera would have), then the background, then the face."""
    if look.even_colours:
        image = apply_gains(image, gains)
    if look.blur_background:
        if mask is None:
            raise BlurUnavailable(
                "The person outline of this photo is not ready yet, so its background "
                "cannot be blurred. Try again in a minute."
            )
        image = blur_background(image, mask)
    if look.blur_face:
        image = blur_face(image, landmarks)
    return image


def source_image(
    photo: Photo, user_id: int, look: Look, gains: list[float] | None = None
) -> Image.Image:
    path = storage.variant_path(user_id, photo.file_id, "full")
    image = Image.open(path).convert("RGB")
    return styled(image, photo.landmarks, look, gains, person_mask(user_id, photo, look))


def person_mask(user_id: int, photo: Photo, look: Look) -> Image.Image | None:
    """The photo's mask, computed now if it is missing (needs the segmentation model)."""
    if not look.blur_background:
        return None
    from app.alignment_service import write_mask

    path = storage.variant_path(user_id, photo.file_id, "mask")
    if not path.exists() and photo.landmarks:
        write_mask(user_id, photo.file_id, photo.landmarks)
    return Image.open(path) if path.exists() else None


def render_aligned(
    image: Image.Image,
    matrix: np.ndarray,
    frame: tuple[float, float, float, float],
    height: int,
) -> Image.Image:
    """matrix maps the photo's canonical frame to the reference frame (as in the viewer);
    frame (x, y, width, height) is the part of the reference frame to show."""
    fx, fy, fw, fh = frame
    width = round(height * fw / fh)
    out_to_ref = compose(translation(fx, fy), compose(scaling(fh), pixel_to_canonical(height)))
    out_to_in = compose(canonical_to_pixel(image.height), compose(invert(matrix), out_to_ref))
    return image.transform(
        (width, height),
        Image.Transform.AFFINE,
        pillow_affine_data(out_to_in),
        resample=Image.Resampling.BICUBIC,
        fillcolor=STAGE,
    )


def font(size: int) -> ImageFont.ImageFont:
    return ImageFont.load_default(size=size)


CAPTION_LINES = 2  # date, weight: every band has room for both, so panels match


def _caption_metrics(photo_height: int) -> tuple[int, int]:
    """Font size and band height of the caption under a photo of this height."""
    size = max(14, photo_height // 40)
    return size, int(size * (1.6 + 1.35 * CAPTION_LINES))


def _draw_caption(draw: ImageDraw.ImageDraw, x: float, y: float, size: int, lines: list[str]):
    y += size * 0.8
    for i, line in enumerate(line for line in lines if line):
        draw.text(
            (x, y),
            line,
            fill=(17, 20, 24) if i == 0 else (107, 114, 128),
            font=font(size if i == 0 else int(size * 0.8)),
        )
        y += size * 1.35


WORDMARK = Path(__file__).parent / "assets" / "wordmark.png"


@lru_cache
def _wordmark(height: int) -> Image.Image:
    mark = Image.open(WORDMARK).convert("RGBA")
    return mark.resize((round(mark.width * height / mark.height), height), Image.Resampling.LANCZOS)


def caption(image: Image.Image, lines: list[str], logo: bool = False) -> Image.Image:
    """Date and weight on a light band under the photo, and the Flex wordmark at the bottom
    right when logo is set. The band height does not depend on the lines, so every
    timelapse frame has the same size, with or without a weight."""
    size, band = _caption_metrics(image.height)
    out = Image.new("RGB", (image.width, image.height + band), (255, 255, 255))
    out.paste(image, (0, 0))
    _draw_caption(ImageDraw.Draw(out), size, image.height, size, lines)
    if logo:
        mark = _wordmark(round(size * 1.3))
        x = image.width - size - mark.width
        y = image.height + (band - mark.height) // 2
        out.paste(mark, (x, y), mark)
    return out


def sheet(panels: list[tuple[Image.Image, list[str]]], columns: int) -> Image.Image:
    """Photos of the same size in a grid, each with its caption band, on white with the same
    margin on every side. A last, incomplete row is centred."""
    width, height = panels[0][0].size
    size, band = _caption_metrics(height)
    margin = gap = max(24, height // 30)
    rows = -(-len(panels) // columns)
    out = Image.new(
        "RGB",
        (
            2 * margin + columns * width + (columns - 1) * gap,
            2 * margin + rows * (height + band) + (rows - 1) * gap,
        ),
        (255, 255, 255),
    )
    draw = ImageDraw.Draw(out)
    for i, (image, lines) in enumerate(panels):
        row, col = divmod(i, columns)
        in_row = min(columns, len(panels) - row * columns)
        x = margin + col * (width + gap) + (columns - in_row) * (width + gap) // 2
        y = margin + row * (height + band + gap)
        out.paste(image, (x, y))
        _draw_caption(draw, x, y + height, size, lines)
    return out


def recap(
    top: Image.Image,
    title: str,
    stats: list[str],
    series: list[tuple[float, float]],
) -> Image.Image:
    """A sheet (top) with a band under it: the title and stats on the left, a small line
    chart of series (x, y, both 0-1, y up) on the right, the wordmark at the bottom right."""
    size = max(18, top.width // 60)
    margin = max(24, top.height // 30)
    band = int(size * (2.6 + 1.5 * len(stats))) + margin
    out = Image.new("RGB", (top.width, top.height + band), (255, 255, 255))
    out.paste(top, (0, 0))
    draw = ImageDraw.Draw(out)
    y0 = top.height
    draw.text((margin, y0), title, fill=(17, 20, 24), font=font(int(size * 1.6)))
    y = y0 + size * 2.4
    for line in stats:
        draw.text((margin, y), line, fill=(75, 85, 99), font=font(size))
        y += size * 1.5

    if len(series) >= 2:
        left, right = top.width // 2, top.width - margin
        chart_top, chart_bottom = y0 + size * 0.6, top.height + band - margin - size * 2.2
        draw.line([(left, chart_bottom), (right, chart_bottom)], fill=(230, 232, 236), width=2)
        points = [
            (left + x * (right - left), chart_bottom - y_ * (chart_bottom - chart_top))
            for x, y_ in series
        ]
        draw.line(points, fill=(47, 91, 234), width=max(3, size // 6), joint="curve")
        r = max(4, size // 4)
        for px, py in (points[0], points[-1]):
            draw.ellipse((px - r, py - r, px + r, py + r), fill=(47, 91, 234))

    mark = _wordmark(round(size * 1.4))
    out.paste(mark, (top.width - margin - mark.width, out.height - margin - mark.height), mark)
    return out
