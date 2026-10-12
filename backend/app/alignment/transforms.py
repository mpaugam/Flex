"""Building the matrices the viewer renders. Pure numpy.

Every matrix maps a photo's canonical frame (height 1, width = its aspect) to the reference's
canonical frame, which is the viewer's SVG viewBox "0 0 refAspect 1".
"""

import numpy as np

from app.alignment.geometry import compose, scaling, translation


def centered_identity(aspect: float, ref_aspect: float) -> np.ndarray:
    """Fallback when there is nothing to fit: same height, centered horizontally."""
    return translation((ref_aspect - aspect) / 2, 0.0)


def mirror(aspect: float) -> np.ndarray:
    """Horizontal flip of a photo inside its own canonical frame."""
    return compose(translation(aspect, 0.0), scaling(-1.0, 1.0))


def manual(dx: float, dy: float, scale: float, rot_deg: float, ref_aspect: float) -> np.ndarray:
    """Manual adjustment: scale and rotate about the stage center, then move by (dx, dy).
    Units are canonical (fractions of the stage height). Positive angles turn clockwise on
    screen, since image y points down."""
    center = np.array([ref_aspect / 2, 0.5])
    c, s = np.cos(np.radians(rot_deg)) * scale, np.sin(np.radians(rot_deg)) * scale
    linear = np.array([[c, -s], [s, c]])
    t = center + np.array([dx, dy]) - linear @ center
    return np.hstack([linear, t[:, None]])


def is_identity_adjustment(dx: float, dy: float, scale: float, rot_deg: float) -> bool:
    return dx == 0 and dy == 0 and scale == 1 and rot_deg == 0


def medoid_index(aligned: list[dict[str, np.ndarray]], names: tuple[str, ...]) -> int | None:
    """Index of the photo closest to all the others, comparing their anchors once aligned in
    the same frame (one vectorised pass instead of fitting every pair)."""
    if not aligned:
        return None
    points = np.full((len(aligned), len(names), 2), np.nan)
    for i, pts in enumerate(aligned):
        for j, name in enumerate(names):
            if name in pts:
                points[i, j] = pts[name]
    diff = points[:, None] - points[None, :]  # (n, n, k, 2)
    dist = np.sqrt(np.nanmean(np.sum(diff**2, axis=-1), axis=-1))  # RMS over shared points
    dist = np.where(np.isnan(dist), 1.0, dist)
    return int(np.argmin(dist.sum(axis=1)))
