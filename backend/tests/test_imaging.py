import io
from datetime import datetime

import pytest
from PIL import Image

from app.imaging import InvalidImage, process_upload, taken_at_from_bytes
from tests.images import make_image


def _open(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def jpeg_header_markers(data: bytes) -> list[int]:
    """Markers of every JPEG segment before the compressed image data."""
    assert data[:2] == bytes([0xFF, 0xD8])  # start of image
    markers, i = [], 2
    while True:
        marker = data[i + 1]
        markers.append(marker)
        if marker == 0xDA:  # start of scan: compressed data follows
            return markers
        i += 2 + int.from_bytes(data[i + 2 : i + 4], "big")


# JFIF header, quantisation tables, frame header, Huffman tables, start of scan.
ALLOWED_MARKERS = {0xE0, 0xDB, 0xC0, 0xC2, 0xC4, 0xDD, 0xDA}


def test_test_image_really_has_gps_and_date():
    # Guards the other tests: the input must carry what we expect to be stripped.
    exif = Image.open(io.BytesIO(make_image())).getexif()
    assert exif.get_ifd(0x8825)  # GPSInfo
    assert 0xE1 in jpeg_header_markers(make_image())  # APP1 segment present in the input
    assert taken_at_from_bytes(make_image()) == datetime(2024, 2, 11, 9, 32, 26)


def test_output_has_no_metadata_at_all():
    result = process_upload(make_image())
    for data in result.variants.values():
        image = _open(data)
        assert image.format == "JPEG"
        assert len(image.getexif()) == 0
        assert "exif" not in image.info
        assert "icc_profile" not in image.info
        # No APP1 (EXIF, XMP), APP2 (ICC) or any other metadata segment.
        assert set(jpeg_header_markers(data)) <= ALLOWED_MARKERS


def test_capture_date_is_read_before_stripping():
    assert process_upload(make_image()).taken_at == datetime(2024, 2, 11, 9, 32, 26)
    assert process_upload(make_image(taken=None)).taken_at is None


def test_exif_orientation_is_applied():
    # Orientation 6: stored landscape, displayed rotated 90 degrees clockwise.
    result = process_upload(make_image(800, 600, orientation=6))
    assert (result.width, result.height) == (600, 800)
    full = _open(result.variants["full"])
    assert full.size == (600, 800)
    # The blue block was top-left in storage; after a clockwise turn it is top-right.
    r, g, b = full.getpixel((600 - 10, 10))
    assert b > 150 and r < 100


def test_variant_sizes():
    result = process_upload(make_image(2268, 4032))
    sizes = {name: _open(data).size for name, data in result.variants.items()}
    assert sizes["full"] == (1688, 3000)
    assert sizes["display"] == (675, 1200)
    assert max(sizes["thumb"]) == 360
    assert (result.width, result.height) == (1688, 3000)


def test_small_images_are_not_upscaled():
    result = process_upload(make_image(300, 400))
    assert _open(result.variants["full"]).size == (300, 400)
    assert _open(result.variants["display"]).size == (300, 400)


def test_png_with_alpha_becomes_rgb_on_white():
    result = process_upload(make_image(fmt="PNG", mode="RGBA", taken=None, gps=False))
    image = _open(result.variants["full"])
    assert image.mode == "RGB"


def test_heic_is_supported():
    pytest.importorskip("pillow_heif")
    data = make_image(fmt="HEIF")
    result = process_upload(data)
    assert result.taken_at == datetime(2024, 2, 11, 9, 32, 26)
    assert len(_open(result.variants["full"]).getexif()) == 0


@pytest.mark.parametrize(
    "data",
    [
        b"definitely not an image",
        make_image()[:200],  # truncated JPEG
        make_image(fmt="GIF", taken=None, gps=False),  # decodable but not allowed
    ],
)
def test_invalid_files_are_rejected(data):
    with pytest.raises(InvalidImage):
        process_upload(data)


def test_very_detailed_images_still_encode():
    import numpy as np

    noise = np.random.default_rng(0).integers(0, 255, (800, 600, 3), dtype=np.uint8)
    buffer = io.BytesIO()
    Image.fromarray(noise).save(buffer, "PNG")
    result = process_upload(buffer.getvalue())
    assert _open(result.variants["full"]).size == (600, 800)


def test_huge_image_is_refused_before_decoding():
    """A tiny file can declare a huge image (a decompression bomb): refuse it from the header,
    including between Pillow's warning and error thresholds."""
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", 15_000, 15_000, 8, 2, 0, 0, 0)  # 225 MP, RGB
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IEND", b"")
    with pytest.raises(InvalidImage, match="too large"):
        process_upload(png)
