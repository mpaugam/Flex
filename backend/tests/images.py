"""Generated test images (no real photos in the repo)."""

import io

import pillow_heif
from PIL import ExifTags, Image

pillow_heif.register_heif_opener()


def make_image(
    width: int = 600,
    height: int = 800,
    fmt: str = "JPEG",
    taken: str | None = "2024:02:11 09:32:26",
    orientation: int | None = None,
    gps: bool = True,
    mode: str = "RGB",
) -> bytes:
    color = (200, 60, 40, 128) if mode == "RGBA" else (200, 60, 40)
    image = Image.new(mode, (width, height), color)
    # A blue block in the top-left corner, to check that orientation is applied.
    image.paste((20, 40, 220) + ((255,) if mode == "RGBA" else ()), (0, 0, width // 4, height // 4))
    exif = Image.Exif()
    if taken:
        exif[ExifTags.Base.DateTime] = taken
        exif.get_ifd(ExifTags.IFD.Exif)[ExifTags.Base.DateTimeOriginal] = taken
    if orientation:
        exif[ExifTags.Base.Orientation] = orientation
    if gps:
        gps_ifd = exif.get_ifd(ExifTags.IFD.GPSInfo)
        gps_ifd[ExifTags.GPS.GPSLatitudeRef] = "N"
        gps_ifd[ExifTags.GPS.GPSLatitude] = (48.0, 51.0, 24.0)
        gps_ifd[ExifTags.GPS.GPSLongitudeRef] = "E"
        gps_ifd[ExifTags.GPS.GPSLongitude] = (2.0, 21.0, 3.0)
    buffer = io.BytesIO()
    kwargs = {"exif": exif} if fmt in ("JPEG", "PNG", "WEBP", "HEIF") else {}
    image.save(buffer, fmt, **kwargs)
    return buffer.getvalue()
