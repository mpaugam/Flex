"""2D similarity and affine helpers.

A 2x3 matrix M maps a column point p to M[:, :2] @ p + M[:, 2]. Pixel coordinates use the
center convention (see app.pose.base). Canonical coordinates put the image in a frame of
height 1 and width aspect = width / height: x_c = x_norm * aspect, y_c = y_norm.
"""

from dataclasses import dataclass

import numpy as np

IDENTITY = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])


@dataclass(frozen=True)
class Similarity:
    """p -> scale * R(rotation) @ p + (tx, ty). Rotation in radians, counterclockwise in a
    y-up frame, which is clockwise on screen because image y points down."""

    scale: float = 1.0
    rotation: float = 0.0
    tx: float = 0.0
    ty: float = 0.0

    @property
    def matrix(self) -> np.ndarray:
        c, s = np.cos(self.rotation) * self.scale, np.sin(self.rotation) * self.scale
        return np.array([[c, -s, self.tx], [s, c, self.ty]])

    @classmethod
    def from_matrix(cls, m: np.ndarray) -> "Similarity":
        scale = float(np.hypot(m[0, 0], m[1, 0]))
        rotation = float(np.arctan2(m[1, 0], m[0, 0]))
        return cls(scale, rotation, float(m[0, 2]), float(m[1, 2]))

    def apply(self, points: np.ndarray) -> np.ndarray:
        return apply(self.matrix, points)


def apply(m: np.ndarray, points: np.ndarray) -> np.ndarray:
    points = np.asarray(points, dtype=float)
    return points @ m[:, :2].T + m[:, 2]


def compose(outer: np.ndarray, inner: np.ndarray) -> np.ndarray:
    """Matrix of p -> outer(inner(p))."""
    linear = outer[:, :2] @ inner[:, :2]
    return np.hstack([linear, (outer[:, :2] @ inner[:, 2] + outer[:, 2])[:, None]])


def invert(m: np.ndarray) -> np.ndarray:
    linear = np.linalg.inv(m[:, :2])
    return np.hstack([linear, (-linear @ m[:, 2])[:, None]])


def scaling(sx: float, sy: float | None = None) -> np.ndarray:
    return np.array([[sx, 0.0, 0.0], [0.0, sx if sy is None else sy, 0.0]])


def translation(tx: float, ty: float) -> np.ndarray:
    return np.array([[1.0, 0.0, tx], [0.0, 1.0, ty]])


def pixel_to_canonical(height: int) -> np.ndarray:
    """Center-convention pixels -> canonical units (edges of the image at 0 and aspect)."""
    return compose(scaling(1.0 / height), translation(0.5, 0.5))


def canonical_to_pixel(height: int) -> np.ndarray:
    return invert(pixel_to_canonical(height))


def pillow_affine_data(out_to_in: np.ndarray) -> tuple[float, ...]:
    """Data for PIL.Image.transform(AFFINE) from a center-convention matrix mapping output
    pixels to input pixels. Pillow puts pixel edges on integers, so shift by half a pixel
    on both sides (checked by tests/test_geometry.py)."""
    half = translation(0.5, 0.5)
    m = compose(half, compose(out_to_in, invert(half)))
    return tuple(float(v) for v in m.reshape(-1))


def svg_matrix(m: np.ndarray) -> list[float]:
    """SVG matrix(a, b, c, d, e, f) for a 2x3 matrix."""
    return [m[0, 0], m[1, 0], m[0, 1], m[1, 1], m[0, 2], m[1, 2]]
