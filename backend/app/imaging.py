"""Image decoding and normalisation for uploads. Pure functions, no database or files.

Every upload is decoded with Pillow (never trusted by extension), rotated upright from its
EXIF orientation, converted to sRGB, and re-encoded as JPEG without any metadata (no EXIF,
no GPS, no ICC profile left over).
"""

import io
import warnings
from dataclasses import dataclass
from datetime import datetime

import pillow_heif
from PIL import ExifTags, Image, ImageCms, ImageOps, UnidentifiedImageError

pillow_heif.register_heif_opener()

ALLOWED_FORMATS = {"JPEG", "MPO", "PNG", "WEBP", "HEIF"}
# Rejects decompression bombs. 24k x 24k covers any phone or camera.
# Largest accepted image, checked from the header before decoding: 120 megapixels covers
# every phone (108 MP sensors; 200 MP ones save binned 12 to 50 MP photos by default) and
# keeps decoding under about 1.5 GB. Pillow's own bomb check only fails at twice its limit.
MAX_PIXELS = 120_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

# Long side in pixels of each stored variant.
VARIANTS = {"full": 3000, "display": 1200, "thumb": 360}
JPEG_QUALITY = {"full": 92, "display": 88, "thumb": 80}

_SRGB = ImageCms.createProfile("sRGB")


class InvalidImage(ValueError):
    pass


@dataclass
class ProcessedImage:
    width: int  # of the full variant, upright
    height: int
    taken_at: datetime | None
    variants: dict[str, bytes]  # variant name -> JPEG bytes


def _open(data: bytes, load: bool = True) -> Image.Image:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(data))
        if image.format not in ALLOWED_FORMATS:
            raise InvalidImage(f"Unsupported image type: {image.format}")
        if image.width * image.height > MAX_PIXELS:
            raise InvalidImage("Image is too large")
        if load:
            image.load()
    except InvalidImage:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise InvalidImage("Not a readable image") from exc
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise InvalidImage("Image is too large") from exc
    return image


def read_taken_at(image: Image.Image) -> datetime | None:
    """Capture date from EXIF DateTimeOriginal (camera local time), else DateTime."""
    exif = image.getexif()
    raw = exif.get_ifd(ExifTags.IFD.Exif).get(ExifTags.Base.DateTimeOriginal) or exif.get(
        ExifTags.Base.DateTime
    )
    if not isinstance(raw, str):
        return None
    try:
        return datetime.strptime(raw.strip().rstrip("\x00"), "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def taken_at_from_bytes(data: bytes) -> datetime | None:
    return read_taken_at(_open(data, load=False))


def _to_srgb(image: Image.Image) -> Image.Image:
    icc = image.info.get("icc_profile")
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        image = background
    elif image.mode != "RGB":
        image = image.convert("RGB")
    if icc:
        try:
            source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            image = ImageCms.profileToProfile(image, source, _SRGB, outputMode="RGB")
        except (ImageCms.PyCMSError, OSError):
            pass  # Broken profile: keep the pixels as they are, assume sRGB.
    return image


def _encode(image: Image.Image, quality: int) -> bytes:
    # No exif= and no icc_profile= arguments: the output carries no metadata.
    options = {"quality": quality, "subsampling": 0}
    buffer = io.BytesIO()
    try:
        image.save(buffer, "JPEG", optimize=True, progressive=True, **options)
    except OSError:
        # Optimized and progressive JPEGs need the whole file in a buffer that Pillow sizes
        # at width x height bytes; a very detailed image at 4:4:4 can exceed it. The plain
        # encoder streams and always works.
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", **options)
    return buffer.getvalue()


def _resized(image: Image.Image, long_side: int) -> Image.Image:
    scale = long_side / max(image.size)
    if scale >= 1:
        return image
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    return image.resize(size, Image.Resampling.LANCZOS, reducing_gap=3.0)


def process_upload(data: bytes) -> ProcessedImage:
    image = _open(data)
    taken_at = read_taken_at(image)
    image = ImageOps.exif_transpose(image)
    image = _to_srgb(image)

    variants: dict[str, bytes] = {}
    source = image
    # Each variant is resampled from the previous, larger one (cheaper, same quality
    # with Lanczos at these ratios). Alignment always works from "full".
    for name, long_side in VARIANTS.items():
        source = _resized(source, long_side)
        if name == "full":
            width, height = source.size
        variants[name] = _encode(source, JPEG_QUALITY[name])
    return ProcessedImage(width=width, height=height, taken_at=taken_at, variants=variants)
