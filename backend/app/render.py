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
    """The person sharp (mask white), everything else blurred. The blur only averages
    background pixels (blur of the background, divided by the blur of its weight), so the
    body's colours do not bleed into the room as a light halo around the outline."""
    mask = mask.convert("L").resize(image.size, Image.Resampling.BILINEAR)
    radius = BACKGROUND_BLUR * image.height
    gauss = ImageFilter.GaussianBlur(radius)
    background = 255 - np.asarray(mask, dtype=np.uint16)
    premultiplied = (np.asarray(image, dtype=np.uint16) * background[..., None] // 255).astype(
        np.uint8
    )
    spread = np.asarray(Image.fromarray(premultiplied, "RGB").filter(gauss), dtype=np.float32)
    norm = np.asarray(
        Image.fromarray(background.astype(np.uint8), "L").filter(gauss), dtype=np.float32
    )
    blurred = spread * 255 / np.maximum(norm, 1)[..., None]
    blurred = Image.fromarray(np.clip(blurred, 0, 255).astype(np.uint8), "RGB")
    # A slightly tighter outline for the sharp person: its soft edge stays on the body.
    return Image.composite(image, blurred, mask.filter(ImageFilter.MinFilter(3)))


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
    frame (x, y, width, height) is the part of the reference frame to show. Corners the
    photo does not cover (after a rotation or a scale) take a soft neutral from the photo's
    own tones, so they read as part of the picture rather than as a grey slab."""
    fx, fy, fw, fh = frame
    width = round(height * fw / fh)
    out_to_ref = compose(translation(fx, fy), compose(scaling(fh), pixel_to_canonical(height)))
    out_to_in = compose(canonical_to_pixel(image.height), compose(invert(matrix), out_to_ref))
    return image.transform(
        (width, height),
        Image.Transform.AFFINE,
        pillow_affine_data(out_to_in),
        resample=Image.Resampling.BICUBIC,
        fillcolor=neutral_fill(image),
    )


def neutral_fill(image: Image.Image) -> tuple[int, int, int]:
    """The photo's mean colour, half desaturated and lifted towards light grey."""
    r, g, b = image.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))[:3]
    grey = (r + g + b) / 3
    return tuple(round(0.5 * (0.5 * c + 0.5 * grey) + 0.5 * 236) for c in (r, g, b))


# --- Typography and colours of every exported image (the web app's tokens) ---

FONT_FILE = Path(__file__).parent / "assets" / "Inter.ttf"  # SIL OFL, see Inter-LICENSE.txt
INK = (17, 20, 24)
MUTED = (107, 114, 128)
FAINT = (156, 163, 175)
LINE = (230, 232, 236)
ACCENT = (47, 91, 234)
PAPER = (255, 255, 255)
PILL = (241, 243, 246)


@lru_cache(maxsize=64)
def font(size: int, weight: int = 400) -> ImageFont.FreeTypeFont:
    """Inter at a weight (100 to 900): the same typeface as the app."""
    face = ImageFont.truetype(str(FONT_FILE), max(8, int(size)))
    face.set_variation_by_axes([weight])
    return face


def _text_width(text: str, face: ImageFont.FreeTypeFont) -> float:
    return face.getlength(text)


def _rounded(image: Image.Image, radius: int) -> Image.Image:
    """A mask with rounded corners, the size of image."""
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, image.width - 1, image.height - 1), radius, fill=255
    )
    return mask


def _pill(draw: ImageDraw.ImageDraw, x: float, y: float, text: str, face, pad: float) -> float:
    """A rounded label; returns its width."""
    w = _text_width(text, face)
    h = face.size * 1.45
    draw.rounded_rectangle((x, y, x + w + 2 * pad, y + h), h / 2, fill=PILL)
    draw.text((x + pad, y + h / 2), text, fill=MUTED, font=face, anchor="lm")
    return w + 2 * pad


@dataclass
class Panel:
    """One photo of a sheet, with its caption."""

    image: Image.Image
    date: str
    metrics: str = ""  # weight, body fat
    delta: str = ""  # change since the first photo of the sheet


def _caption_metrics(photo_height: int) -> tuple[int, int]:
    """Font size and band height of the caption under a photo of this height. Fixed for two
    lines, so every panel (and every timelapse frame) has the same size."""
    size = max(14, photo_height // 38)
    return size, int(size * 3.9)


def _draw_caption(
    draw: ImageDraw.ImageDraw, x: float, y: float, width: float, size: int, panel: Panel
):
    date_face = font(size, 600)
    draw.text((x, y + size * 0.75), panel.date, fill=INK, font=date_face)
    if panel.metrics:
        draw.text((x, y + size * 2.2), panel.metrics, fill=MUTED, font=font(int(size * 0.82)))
    if panel.delta:
        face = font(int(size * 0.78), 600)
        w = _text_width(panel.delta, face) + size * 1.1
        _pill(draw, x + width - w, y + size * 0.72, panel.delta, face, size * 0.55)


WORDMARK = Path(__file__).parent / "assets" / "wordmark.png"


@lru_cache
def _wordmark(height: int) -> Image.Image:
    mark = Image.open(WORDMARK).convert("RGBA")
    return mark.resize((round(mark.width * height / mark.height), height), Image.Resampling.LANCZOS)


def caption(image: Image.Image, lines: list[str], logo: bool = False) -> Image.Image:
    """A timelapse frame: the photo, the date and weight on a white band under it, and the
    Flex wordmark at the bottom right when logo is set. Same size for every frame."""
    size, band = _caption_metrics(image.height)
    out = Image.new("RGB", (image.width, image.height + band), PAPER)
    out.paste(image, (0, 0))
    draw = ImageDraw.Draw(out)
    _draw_caption(
        draw,
        size,
        image.height,
        image.width - 2 * size,
        size,
        Panel(image, *(lines + ["", ""])[:2]),
    )
    if logo:
        mark = _wordmark(round(size * 1.25))
        out.paste(
            mark, (image.width - size - mark.width, image.height + (band - mark.height) // 2), mark
        )
    return out


def _footer(out: Image.Image, margin: int, y: int, size: int, text: str) -> None:
    """A hairline, the sheet's subject on the left, the wordmark on the right."""
    draw = ImageDraw.Draw(out)
    draw.line((margin, y, out.width - margin, y), fill=LINE, width=max(1, size // 14))
    mid = y + (out.height - y) // 2
    draw.text((margin, mid), text, fill=MUTED, font=font(int(size * 0.85), 500), anchor="lm")
    mark = _wordmark(round(size * 1.2))
    out.paste(mark, (out.width - margin - mark.width, mid - mark.height // 2), mark)


def sheet(panels: list[Panel], columns: int, footer: str = "") -> Image.Image:
    """Photos of the same size in a grid, rounded, each with its caption, on white with the
    same margin on every side, and a footer. A last, incomplete row is centred."""
    width, height = panels[0].image.size
    size, band = _caption_metrics(height)
    margin = gap = max(28, height // 26)
    radius = max(8, height // 60)
    rows = -(-len(panels) // columns)
    foot = int(size * 3.2) if footer else 0
    out = Image.new(
        "RGB",
        (
            2 * margin + columns * width + (columns - 1) * gap,
            2 * margin + rows * (height + band) + (rows - 1) * gap + foot,
        ),
        PAPER,
    )
    draw = ImageDraw.Draw(out)
    for i, panel in enumerate(panels):
        row, col = divmod(i, columns)
        in_row = min(columns, len(panels) - row * columns)
        x = margin + col * (width + gap) + (columns - in_row) * (width + gap) // 2
        y = margin + row * (height + band + gap)
        out.paste(panel.image, (x, y), _rounded(panel.image, radius))
        _draw_caption(draw, x, y + height, width, size, panel)
    if footer:
        _footer(out, margin, out.height - margin - foot + size // 2, size, footer)
    return out


def grid(
    cells: list[list[Image.Image | None]],
    row_labels: list[str],
    captions: list[list[str]],
    cell_size: tuple[int, int],
    footer: str = "",
) -> Image.Image:
    """Rows of photos (one row per slot, one column per session), every cell the same size
    with the photo centred in it, an empty rounded cell where a session has no photo of that
    slot. The row's name sits on its first cell, the captions (date, then up to two lines)
    under each column, then a footer."""
    columns = len(captions)
    cell_w, cell_h = cell_size
    margin = gap = max(12, cell_w // 14)
    radius = max(6, cell_w // 40)
    size = max(11, min(cell_h // 26, cell_w // 12))
    caption_h = int(size * (1.5 + 1.3 * max((len(c) - 1 for c in captions), default=0))) + size
    foot = int(size * 3.2) if footer else 0
    out = Image.new(
        "RGB",
        (
            2 * margin + columns * cell_w + (columns - 1) * gap,
            2 * margin + len(cells) * cell_h + (len(cells) - 1) * gap + caption_h + foot,
        ),
        PAPER,
    )
    draw = ImageDraw.Draw(out)
    label_face = font(int(size * 0.8), 600)
    for row, (images, label) in enumerate(zip(cells, row_labels, strict=True)):
        y = margin + row * (cell_h + gap)
        for col, image in enumerate(images):
            x = margin + col * (cell_w + gap)
            if image is None:
                draw.rounded_rectangle((x, y, x + cell_w - 1, y + cell_h - 1), radius, fill=PILL)
                draw.text(
                    (x + cell_w / 2, y + cell_h / 2),
                    "no photo",
                    fill=FAINT,
                    font=font(int(size * 0.85), 500),
                    anchor="mm",
                )
                continue
            if image.size != (cell_w, cell_h):
                image = image.copy()
                image.thumbnail((cell_w, cell_h), Image.Resampling.LANCZOS)
            px, py = x + (cell_w - image.width) // 2, y + (cell_h - image.height) // 2
            out.paste(image, (px, py), _rounded(image, radius))
        _pill(draw, margin + size * 0.5, y + size * 0.5, label, label_face, size * 0.5)
    y = margin + len(cells) * (cell_h + gap) - gap + int(size * 0.6)
    for col, lines in enumerate(captions):
        x = margin + col * (cell_w + gap)
        for i, line in enumerate(lines):
            face = font(size, 600) if i == 0 else font(int(size * 0.82))
            draw.text(
                (x, y + i * size * 1.3),
                _fit(line, face, cell_w),
                fill=INK if i == 0 else MUTED,
                font=face,
            )
    if footer:
        _footer(out, margin, out.height - margin - foot + size // 2, size, footer)
    return out


def _fit(text: str, face, width: float) -> str:
    """The text, cut with an ellipsis if it is wider than width."""
    if _text_width(text, face) <= width:
        return text
    while text and _text_width(text + "…", face) > width:
        text = text[:-1]
    return text + "…"


def recap(
    top: Image.Image,
    title: str,
    subtitle: str,
    tiles: list[tuple[str, str]],
    series: list[tuple[float, float]],
    series_labels: tuple[str, str] = ("", ""),
) -> Image.Image:
    """A year in review: a sheet (top), then the title, stat tiles (label, value), and a
    small area chart of series (x, y, both 0-1, y up) with its first and last values."""
    margin = max(28, top.height // 26)
    size = max(18, top.width // 58)
    band = int(size * 11)
    out = Image.new("RGB", (top.width, top.height + band), PAPER)
    out.paste(top, (0, 0))
    draw = ImageDraw.Draw(out)
    y0 = top.height - margin // 2
    draw.text((margin, y0), title, fill=INK, font=font(int(size * 1.9), 700))
    draw.text((margin, y0 + size * 2.6), subtitle, fill=MUTED, font=font(int(size * 0.9)))

    # Stat tiles, left half.
    tx, ty = margin, y0 + size * 4.4
    tile_w = (top.width / 2 - margin) / max(1, len(tiles))
    for label, value in tiles:
        draw.text((tx, ty), label.upper(), fill=FAINT, font=font(int(size * 0.62), 600))
        draw.text((tx, ty + size * 1.1), value, fill=INK, font=font(int(size * 1.45), 700))
        tx += tile_w

    # Area chart, right half.
    if len(series) >= 2:
        left, right = top.width / 2 + margin, top.width - margin
        chart_top, chart_bottom = y0 + size * 1.2, out.height - margin - size * 3.0
        pts = [
            (left + x * (right - left), chart_bottom - y * (chart_bottom - chart_top))
            for x, y in series
        ]
        area = Image.new("RGBA", out.size, (0, 0, 0, 0))
        ImageDraw.Draw(area).polygon(
            [(pts[0][0], chart_bottom), *pts, (pts[-1][0], chart_bottom)], fill=(*ACCENT, 28)
        )
        out.paste(area, (0, 0), area)
        draw = ImageDraw.Draw(out)
        draw.line((left, chart_bottom, right, chart_bottom), fill=LINE, width=2)
        draw.line(pts, fill=ACCENT, width=max(3, size // 6), joint="curve")
        r = max(5, size // 4)
        face = font(int(size * 0.7), 600)
        for (px, py), text, anchor in (
            (pts[0], series_labels[0], "lb"),
            (pts[-1], series_labels[1], "rb"),
        ):
            draw.ellipse(
                (px - r, py - r, px + r, py + r), fill=ACCENT, outline=PAPER, width=max(2, r // 2)
            )
            if text:
                draw.text((px, py - r * 1.8), text, fill=INK, font=face, anchor=anchor)

    mark = _wordmark(round(size * 1.2))
    out.paste(
        mark, (top.width - margin - mark.width, out.height - margin - mark.height + size // 3), mark
    )
    return out


# --- Social cards: Instagram story (9:16) and post (4:5) ---

SOCIAL_SIZES = {"story": (1080, 1920), "post": (1080, 1350)}
NIGHT_TOP, NIGHT_BOTTOM = (11, 13, 18), (20, 24, 36)
NIGHT_CARD = (31, 36, 50)
NIGHT_TEXT, NIGHT_MUTED = (244, 246, 250), (160, 168, 184)
NIGHT_ACCENT = (129, 153, 255)


def _vertical_gradient(size: tuple[int, int], top, bottom) -> Image.Image:
    width, height = size
    column = Image.linear_gradient("L").resize((1, height))
    base = Image.new("RGB", (1, height), top)
    out = Image.composite(Image.new("RGB", (1, height), bottom), base, column)
    return out.resize((width, height))


def _glow(out: Image.Image, centre: tuple[int, int], radius: int, colour, strength: int) -> None:
    """A soft coloured light behind the photos."""
    layer = Image.new("L", out.size, 0)
    x, y = centre
    ImageDraw.Draw(layer).ellipse((x - radius, y - radius, x + radius, y + radius), fill=strength)
    layer = layer.filter(ImageFilter.GaussianBlur(radius // 2))
    out.paste(Image.new("RGB", out.size, colour), (0, 0), layer)


@lru_cache
def _wordmark_night(height: int) -> Image.Image:
    """The wordmark for dark backgrounds: the blue icon in the light accent, the name white."""
    mark = _wordmark(height)
    out = Image.new("RGBA", mark.size, (0, 0, 0, 0))
    src, dst = mark.load(), out.load()
    for x in range(mark.width):
        for y in range(mark.height):
            r, _, b, a = src[x, y]
            if a:
                dst[x, y] = (*(NIGHT_ACCENT if b > r + 40 else NIGHT_TEXT), a)
    return out


def social(
    before: Image.Image,
    after: Image.Image,
    labels: tuple[str, str],
    headline: str,
    subtitle: str,
    tiles: list[tuple[str, str]],
    kind: str = "story",
) -> Image.Image:
    """A before/after card to share: dark, a big headline (the change), the two aligned
    photos side by side with their dates, up to three stat tiles and the Flex name. The
    block is centred in the part Instagram leaves visible (a story's top and bottom bands
    hold its own buttons)."""
    width, height = SOCIAL_SIZES[kind]
    story = kind == "story"
    out = _vertical_gradient((width, height), NIGHT_TOP, NIGHT_BOTTOM)
    margin, gap = 64, 24
    safe_top, safe_bottom = (220, 280) if story else (64, 64)
    headline_size = 112 if story else 92
    header_h = 46 + round(headline_size * 1.25) + 50
    caption_h, tile_h, footer_h = 70, (132 if tiles else 0), 64
    tiles_block = tile_h + 36 if tiles else 0
    box_w = (width - 2 * margin - gap) // 2
    room = height - safe_top - safe_bottom - header_h - 56 - caption_h - 40 - tiles_block - footer_h
    scale = min(box_w / before.width, box_w / after.width, room / max(before.height, after.height))
    photos = [
        image.resize(
            (round(image.width * scale), round(image.height * scale)), Image.Resampling.LANCZOS
        )
        for image in (before, after)
    ]
    photo_h = max(p.height for p in photos)
    content_h = header_h + 56 + photo_h + caption_h + 40 + tiles_block + footer_h
    y = safe_top + (height - safe_top - safe_bottom - content_h) // 2

    _glow(out, (width // 2, y + header_h + 56 + photo_h // 2), int(width * 0.42), ACCENT, 70)
    draw = ImageDraw.Draw(out)
    draw.text((margin, y), "MY PROGRESS", fill=NIGHT_ACCENT, font=font(30, 700))
    draw.text((margin, y + 46), headline, fill=NIGHT_TEXT, font=font(headline_size, 800))
    draw.text((margin, y + header_h - 50), subtitle, fill=NIGHT_MUTED, font=font(34, 500))
    y += header_h + 56

    for i, (photo, label) in enumerate(zip(photos, labels, strict=True)):
        x = margin + i * (box_w + gap) + (box_w - photo.width) // 2
        top = y + photo_h - photo.height
        out.paste(photo, (x, top), _rounded(photo, 32))
        tag, face = ("AFTER" if i else "BEFORE"), font(24, 800)
        light = (255, 255, 255)
        dark = (17, 20, 24)
        tw = _text_width(tag, face)
        draw.rounded_rectangle(
            (x + 20, top + 20, x + 52 + tw, top + 64), 22, fill=light if i else dark
        )
        draw.text((x + 36, top + 42), tag, fill=dark if i else light, font=face, anchor="lm")
        draw.text(
            (x + photo.width / 2, y + photo_h + 40),
            label,
            fill=NIGHT_TEXT,
            font=font(32, 600),
            anchor="mm",
        )
    y += photo_h + caption_h + 40

    if tiles:
        tile_w = (width - 2 * margin - gap * (len(tiles) - 1)) / len(tiles)
        for i, (label, value) in enumerate(tiles):
            x = margin + i * (tile_w + gap)
            draw.rounded_rectangle((x, y, x + tile_w, y + tile_h), 28, fill=NIGHT_CARD)
            draw.text((x + 28, y + 26), label.upper(), fill=NIGHT_MUTED, font=font(24, 700))
            draw.text((x + 28, y + 60), value, fill=NIGHT_TEXT, font=font(46, 800))
        y += tiles_block
    mark = _wordmark_night(56)
    out.paste(mark, (width - margin - mark.width, y + (footer_h - mark.height) // 2), mark)
    return out


def social_frame(
    photo: Image.Image,
    headline: str,
    subtitle: str,
    date: str,
    metrics: str,
    step: tuple[int, int],
    kind: str = "story",
) -> Image.Image:
    """One frame of an animated card: the header of the still card, one big aligned photo
    (the session of this frame), its date and numbers, and a progress bar through the
    sessions. Every frame has the same layout, so only the body moves."""
    width, height = SOCIAL_SIZES[kind]
    story = kind == "story"
    out = _vertical_gradient((width, height), NIGHT_TOP, NIGHT_BOTTOM)
    margin = 64
    safe_top, safe_bottom = (220, 280) if story else (64, 64)
    headline_size = 112 if story else 84
    header_h = 46 + round(headline_size * 1.25) + 50
    under_h, footer_h = 150, 64
    room_h = height - safe_top - safe_bottom - header_h - 48 - under_h - footer_h
    scale = min((width - 2 * margin) / photo.width, room_h / photo.height)
    image = photo.resize(
        (round(photo.width * scale), round(photo.height * scale)), Image.Resampling.LANCZOS
    )
    y = (
        safe_top
        + (height - safe_top - safe_bottom - (header_h + 48 + image.height + under_h + footer_h))
        // 2
    )
    _glow(out, (width // 2, y + header_h + 48 + image.height // 2), int(width * 0.45), ACCENT, 70)
    draw = ImageDraw.Draw(out)
    draw.text((margin, y), "MY PROGRESS", fill=NIGHT_ACCENT, font=font(30, 700))
    draw.text((margin, y + 46), headline, fill=NIGHT_TEXT, font=font(headline_size, 800))
    draw.text((margin, y + header_h - 50), subtitle, fill=NIGHT_MUTED, font=font(34, 500))
    y += header_h + 48
    x = (width - image.width) // 2
    out.paste(image, (x, y), _rounded(image, 36))
    y += image.height + 34
    # The session's date and numbers, then where it is in the series.
    draw.text((margin, y), date, fill=NIGHT_TEXT, font=font(44, 700))
    if metrics:
        draw.text(
            (width - margin, y + 8), metrics, fill=NIGHT_MUTED, font=font(32, 600), anchor="ra"
        )
    bar_y = y + 84
    done, total = step
    draw.rounded_rectangle((margin, bar_y, width - margin, bar_y + 8), 4, fill=NIGHT_CARD)
    filled = margin + (width - 2 * margin) * (done / max(1, total))
    draw.rounded_rectangle(
        (margin, bar_y, max(margin + 8, filled), bar_y + 8), 4, fill=NIGHT_ACCENT
    )
    y = bar_y + under_h - 84
    mark = _wordmark_night(56)
    out.paste(mark, (width - margin - mark.width, y + (footer_h - mark.height) // 2), mark)
    return out
