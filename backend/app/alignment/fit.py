"""Robust weighted similarity fit of a photo's anchors onto the reference's anchors.

The rendered transform is always a similarity (scale, rotation, translation): it never
distorts the body. A change of camera height, distance or tilt cannot be represented by a
similarity, and must not be mistaken for detection errors either, so the fit runs in two
stages:

1. Outlier screen against a "similarity + vertical stretch" model. The stretch absorbs the
   dominant effect of a change of camera height or tilt, so what remains are real detection
   errors. Points rejected here are left out of the final fit. (An unconstrained affine was
   tried first: fitted on three clustered foot points it extrapolated to absurd stretches.)
2. Weighted least-squares similarity on the remaining anchors, with the same rule for every
   photo, so consecutive photos are anchored the same way and the timeline does not jump.

The stretch is reported: above a few percent the camera setup probably changed.
"""

from dataclasses import dataclass, field

import numpy as np

from app.alignment.geometry import Similarity

TUKEY_C = 4.685
# Robust scale floor, as a fraction of body height: residuals below this are detection
# noise and never cause a rejection.
SIGMA_FLOOR = 0.01
MIN_INLIERS = 4
MAX_ROTATION_DEG = 20.0
SCALE_RANGE = (0.5, 2.0)
# Status thresholds (RMS residual / body height). The lab's acceptance bar is 1%, but asking
# the user to review every photo above 1% made the review queue useless (most photos of a
# real history, shot with an imperfect setup, sit between 1 and 2%). Only real problems
# are flagged now.
GOOD_RMS = 0.02
REVIEW_RMS = 0.04
# Above this vertical/horizontal stretch (8%) the camera setup probably changed. Measured
# in the lab: about 1 to 8% between sessions of one setup, 10 to 20% across setups.
CAMERA_STRETCH = 0.08


@dataclass
class FitResult:
    transform: Similarity
    names: list[str]
    residuals: np.ndarray  # per anchor, fraction of the reference body height
    inliers: np.ndarray  # bool per anchor
    rms: float  # inlier RMS of the similarity, fraction of the reference body height
    status: str  # good, review or poor
    reason: str = ""
    weights: np.ndarray = field(default_factory=lambda: np.zeros(0))
    model_rms: float = float("nan")  # inlier RMS of the stretch model: detection consistency
    stretch: float = float("nan")  # vertical stretch of the photo relative to the reference

    @property
    def n_inliers(self) -> int:
        return int(self.inliers.sum())

    @property
    def camera_changed(self) -> bool:
        return bool(np.isfinite(self.stretch) and abs(self.stretch) > CAMERA_STRETCH)


def weighted_similarity(src: np.ndarray, dst: np.ndarray, w: np.ndarray) -> Similarity | None:
    """Weighted Umeyama: the similarity minimising sum w_i |s R src_i + t - dst_i|^2."""
    w = np.asarray(w, dtype=float)
    total = w.sum()
    if total <= 0 or np.count_nonzero(w > 0) < 2:
        return None
    mu_s = (w[:, None] * src).sum(0) / total
    mu_d = (w[:, None] * dst).sum(0) / total
    s0, d0 = src - mu_s, dst - mu_d
    var_s = (w * (s0**2).sum(1)).sum() / total
    if var_s < 1e-12:
        return None
    cov = (w[:, None, None] * (d0[:, :, None] * s0[:, None, :])).sum(0) / total
    u, sv, vt = np.linalg.svd(cov)
    d = np.ones(2)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        d[-1] = -1
    rot = u @ np.diag(d) @ vt  # d forces a proper rotation, never a reflection
    scale = (sv * d).sum() / var_s
    t = mu_d - scale * rot @ mu_s
    return Similarity(
        float(scale), float(np.arctan2(rot[1, 0], rot[0, 0])), float(t[0]), float(t[1])
    )


def _stretch(src: np.ndarray, k: float) -> np.ndarray:
    """Stretch the photo points vertically by (1 + k) about their centroid."""
    out = src.copy()
    cy = src[:, 1].mean()
    out[:, 1] = cy + (src[:, 1] - cy) * (1 + k)
    return out


def fit_stretch_similarity(
    src: np.ndarray,
    dst: np.ndarray,
    w: np.ndarray,
    center: float = 0.0,
    half_range: float = 0.4,
    iterations: int = 28,
) -> tuple[float, Similarity] | None:
    """Similarity after a vertical stretch of the photo: the dominant effect of a change of
    camera height or tilt. The stretch k is found by golden-section search in
    [center - half_range, center + half_range] on the weighted squared error (one parameter,
    smooth, effectively unimodal). 28 iterations narrow 0.8 down to about 1e-6."""

    def cost(k: float) -> float:
        stretched = _stretch(src, k)
        sim = weighted_similarity(stretched, dst, w)
        if sim is None:
            return np.inf
        return float((w * np.sum((sim.apply(stretched) - dst) ** 2, axis=1)).sum())

    lo, hi = center - half_range, center + half_range
    ratio = (np.sqrt(5) - 1) / 2
    a, b = hi - ratio * (hi - lo), lo + ratio * (hi - lo)
    fa, fb = cost(a), cost(b)
    for _ in range(iterations):
        if fa < fb:
            hi, b, fb = b, a, fa
            a = hi - ratio * (hi - lo)
            fa = cost(a)
        else:
            lo, a, fa = a, b, fb
            b = lo + ratio * (hi - lo)
            fb = cost(b)
    k = (lo + hi) / 2
    sim = weighted_similarity(_stretch(src, k), dst, w)
    return None if sim is None else (k, sim)


def screen_outliers(src, dst, weights, body_height) -> tuple[np.ndarray, float, float]:
    """Stage 1: Tukey IRLS against the stretch model. Returns (inlier mask, stretch k,
    inlier RMS of the model as a fraction of body height)."""
    n = len(src)
    floor = SIGMA_FLOOR * body_height
    robust_w = weights.copy()
    k, model_rms = np.nan, np.nan
    for i in range(30):
        # Later iterations only move k a little: search a narrow window around it.
        warm = {} if i == 0 else {"center": k, "half_range": 0.05, "iterations": 20}
        fitted = fit_stretch_similarity(src, dst, robust_w, **warm)
        if fitted is None:
            return np.ones(n, bool), np.nan, np.nan
        k, sim = fitted
        r = np.linalg.norm(sim.apply(_stretch(src, k)) - dst, axis=1)
        inl = robust_w > 0
        mad = np.median(r[inl]) * 1.4826 if inl.any() else floor
        u = r / (TUKEY_C * max(mad, floor))
        new_w = weights * np.where(u < 1, (1 - u**2) ** 2, 0.0)
        converged = np.allclose(new_w, robust_w, atol=1e-6)
        robust_w = new_w
        if converged:
            break
    inliers = robust_w > 0
    if inliers.any():
        model_rms = float(np.sqrt(np.mean(r[inliers] ** 2)) / body_height)
    return inliers, float(k), model_rms


def robust_fit(
    src: np.ndarray,
    dst: np.ndarray,
    weights: np.ndarray,
    body_height: float,
    names: list[str] | None = None,
) -> FitResult:
    """src: photo anchors, dst: reference anchors, both (n, 2) in canonical units.
    body_height: reference body height in the same units, used to express residuals."""
    src, dst = np.asarray(src, float).reshape(-1, 2), np.asarray(dst, float).reshape(-1, 2)
    weights = np.asarray(weights, float)
    names = names or [str(i) for i in range(len(src))]
    n = len(src)
    identity = Similarity()

    def fail(reason: str) -> FitResult:
        nan = np.full(n, np.nan)
        return FitResult(identity, names, nan, np.zeros(n, bool), np.nan, "poor", reason, weights)

    if n < 2 or body_height <= 0:
        return fail("too few landmarks")

    inliers, stretch, model_rms = screen_outliers(src, dst, weights, body_height)
    sim = weighted_similarity(src, dst, weights * inliers)
    if sim is None:
        return fail("degenerate landmarks")

    r = np.linalg.norm(sim.apply(src) - dst, axis=1) / body_height
    rms = float(np.sqrt(np.average(r[inliers] ** 2))) if inliers.any() else np.nan
    result = FitResult(sim, names, r, inliers, rms, "good", "", weights, model_rms, stretch)

    if inliers.sum() < MIN_INLIERS:
        result.status, result.reason = "poor", "too few landmarks"
    elif abs(np.degrees(sim.rotation)) > MAX_ROTATION_DEG:
        result.status, result.reason = "poor", "rotation too large"
    elif not SCALE_RANGE[0] <= sim.scale <= SCALE_RANGE[1]:
        result.status, result.reason = "poor", "scale out of range"
    elif rms <= GOOD_RMS:
        pass
    elif result.camera_changed and result.model_rms <= GOOD_RMS:
        result.status, result.reason = "review", "camera distance or angle looks different"
    elif rms <= REVIEW_RMS:
        result.status, result.reason = "review", "residual above 2%"
    else:
        result.status, result.reason = "poor", "large residual"
    if result.reason in ("too few landmarks", "rotation too large", "scale out of range"):
        result.transform = identity
    return result
