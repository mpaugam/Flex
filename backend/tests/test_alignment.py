"""Alignment math on synthetic landmarks (no model, no real photo)."""

import numpy as np
import pytest
from PIL import Image

from app.alignment.align import align, body_height, canonical_points, needs_mirror
from app.alignment.anchors import facing, visible_side
from app.alignment.fit import (
    GOOD_RMS,
    _stretch,
    fit_stretch_similarity,
    robust_fit,
    weighted_similarity,
)
from app.alignment.geometry import (
    Similarity,
    apply,
    canonical_to_pixel,
    compose,
    invert,
    pillow_affine_data,
    pixel_to_canonical,
    svg_matrix,
)
from app.pose.rtmpose import decode_simcc, robust_mean

RNG = np.random.default_rng(42)

# A standing body in canonical units (height 1), front view, roughly to scale.
BODY = {
    "head": (0.50, 0.08),
    "nose": (0.50, 0.15),
    "left_eye": (0.52, 0.13),
    "right_eye": (0.48, 0.13),
    "left_ear": (0.54, 0.14),
    "right_ear": (0.46, 0.14),
    "neck": (0.50, 0.22),
    "left_shoulder": (0.59, 0.25),
    "right_shoulder": (0.41, 0.25),
    "left_hip": (0.55, 0.52),
    "right_hip": (0.45, 0.52),
    "hip": (0.50, 0.52),
    "left_knee": (0.55, 0.72),
    "right_knee": (0.45, 0.72),
    "left_ankle": (0.55, 0.90),
    "right_ankle": (0.45, 0.90),
    "left_heel": (0.55, 0.92),
    "right_heel": (0.45, 0.92),
    "left_big_toe": (0.56, 0.95),
    "right_big_toe": (0.44, 0.95),
    "left_small_toe": (0.58, 0.94),
    "right_small_toe": (0.42, 0.94),
    "left_elbow": (0.65, 0.40),
    "right_elbow": (0.35, 0.40),
    "left_wrist": (0.67, 0.52),
    "right_wrist": (0.33, 0.52),
}
ASPECT = 1.0


def landmarks(points: dict[str, tuple[float, float]], aspect=ASPECT, score=0.9) -> dict:
    """Canonical points -> stored landmark JSON (normalized x)."""
    return {
        "model": "synthetic",
        "points": {n: [x / aspect, y, score, 0.0005] for n, (x, y) in points.items()},
        "edited": [],
    }


def transformed(sim: Similarity, noise=0.0, stretch=0.0) -> dict[str, tuple[float, float]]:
    names = list(BODY)
    pts = np.array([BODY[n] for n in names])
    if stretch:
        pts = _stretch(pts, stretch)
    pts = sim.apply(pts) + RNG.normal(0, noise, pts.shape)
    return {n: tuple(p) for n, p in zip(names, pts, strict=True)}


# --- geometry ---


def test_similarity_matrix_roundtrip():
    sim = Similarity(1.3, np.radians(7), 0.2, -0.1)
    back = Similarity.from_matrix(sim.matrix)
    assert back.scale == pytest.approx(1.3)
    assert back.rotation == pytest.approx(np.radians(7))
    assert (back.tx, back.ty) == pytest.approx((0.2, -0.1))
    assert compose(invert(sim.matrix), sim.matrix) == pytest.approx(np.eye(2, 3))


def test_svg_matrix_order():
    m = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
    assert svg_matrix(m) == [1.0, 4.0, 2.0, 5.0, 3.0, 6.0]


def test_canonical_pixel_conversions():
    m = pixel_to_canonical(100)
    # Pixel centers: the first pixel center is half a pixel from the edge.
    assert apply(m, np.array([[-0.5, -0.5], [99.5, 99.5]])) == pytest.approx(
        np.array([[0, 0], [1, 1]])
    )
    assert compose(canonical_to_pixel(100), m) == pytest.approx(np.eye(2, 3))


def test_pillow_affine_uses_center_convention():
    """A bright column at x=10 upscaled x2 about the origin, in center convention, must land
    at x=20 (the input pixel covers [9.5, 10.5) which maps to [19, 21)). Pillow alone, with
    its edge convention, would put it at 20.5."""
    a = np.zeros((5, 40), np.float32)
    a[:, 10] = 1.0
    image = Image.fromarray(a, mode="F")
    out_to_in = np.array([[0.5, 0.0, 0.0], [0.0, 1.0, 0.0]])
    out = np.asarray(
        image.transform(
            (80, 5),
            Image.Transform.AFFINE,
            pillow_affine_data(out_to_in),
            resample=Image.Resampling.BILINEAR,
        )
    )[2]
    centroid = (out * np.arange(80)).sum() / out.sum()
    assert centroid == pytest.approx(20.0, abs=0.05)


# --- fitting ---


def test_weighted_similarity_recovers_known_transform():
    truth = Similarity(1.27, np.radians(-4), 0.13, 0.05)
    src = np.array(list(BODY.values()))
    est = weighted_similarity(src, truth.apply(src), np.ones(len(src)))
    assert est.matrix == pytest.approx(truth.matrix, abs=1e-9)


def test_weighted_similarity_rejects_degenerate_input():
    p = np.array([[0.5, 0.5], [0.5, 0.5]])
    assert weighted_similarity(p, p, np.ones(2)) is None
    assert weighted_similarity(p[:1], p[:1], np.ones(1)) is None


def test_align_recovers_transform_with_noise():
    truth = Similarity(0.8, np.radians(3), 0.1, -0.05)
    photo = transformed(truth, noise=0.001)
    fit = align(landmarks(photo), ASPECT, landmarks(BODY), ASPECT, "front")
    est = fit.transform
    assert est.scale == pytest.approx(1 / 0.8, rel=0.01)
    assert est.rotation == pytest.approx(-np.radians(3), abs=np.radians(0.3))
    assert fit.status == "good"
    assert fit.rms < 0.005


def test_one_bad_landmark_cannot_shift_the_photo():
    truth = Similarity(1.0, 0.0, 0.0, 0.0)
    photo = transformed(truth, noise=0.0005)
    clean = align(landmarks(photo), ASPECT, landmarks(BODY), ASPECT, "front")
    photo["left_ankle"] = (photo["left_ankle"][0] + 0.15, photo["left_ankle"][1] - 0.1)
    bad = align(landmarks(photo), ASPECT, landmarks(BODY), ASPECT, "front")
    assert not bad.inliers[bad.names.index("left_ankle")]
    probe = np.array([[0.5, 0.5], [0.5, 0.1], [0.5, 0.9]])
    shift = np.linalg.norm(bad.transform.apply(probe) - clean.transform.apply(probe), axis=1)
    assert shift.max() < 0.002
    assert bad.status == "good"


def test_arms_are_never_used():
    photo = dict(BODY)
    photo["left_wrist"] = (0.9, 0.1)  # flexing: arm raised
    photo["left_elbow"] = (0.8, 0.2)
    fit = align(landmarks(photo), ASPECT, landmarks(BODY), ASPECT, "bonus")
    assert not {"left_wrist", "left_elbow", "right_wrist", "right_elbow"} & set(fit.names)
    assert fit.rms < 1e-6


def test_stretch_is_measured_and_flagged_as_camera_change():
    truth = Similarity(1.1, 0.0, 0.0, 0.0)
    photo = transformed(truth, noise=0.0005, stretch=0.12)
    fit = align(landmarks(photo), ASPECT, landmarks(BODY), ASPECT, "front")
    # The photo is stretched by 12%: the reference needs the inverse stretch.
    assert fit.stretch == pytest.approx(1 / 1.12 - 1, abs=0.01)
    assert fit.camera_changed
    # A camera change is not a detection error: no anchor gets rejected for it.
    assert fit.inliers.all()


def test_large_camera_change_asks_for_review_with_a_hint():
    photo = transformed(Similarity(), noise=0.0005, stretch=0.6)
    fit = align(landmarks(photo), ASPECT, landmarks(BODY), ASPECT, "front")
    assert fit.rms > GOOD_RMS
    assert fit.status == "review"
    assert fit.reason == "camera distance or angle looks different"
    assert fit.inliers.all()


def test_fit_stretch_similarity_recovers_stretch():
    src = np.array(list(BODY.values()))
    truth = Similarity(1.2, np.radians(2), 0.05, 0.0)
    for k in (-0.1, 0.0, 0.07):
        k_est, sim = fit_stretch_similarity(src, truth.apply(_stretch(src, k)), np.ones(len(src)))
        assert k_est == pytest.approx(k, abs=1e-3)
        assert sim.scale == pytest.approx(1.2, rel=1e-3)


@pytest.mark.parametrize(
    ("sim", "reason"),
    [
        (Similarity(1.0, np.radians(30), 0, 0), "rotation too large"),
        (Similarity(3.0, 0.0, 0, 0), "scale out of range"),
    ],
)
def test_implausible_transforms_fall_back_to_identity(sim, reason):
    src = np.array(list(BODY.values()))
    fit = robust_fit(src, sim.apply(src), np.ones(len(src)), 0.82)
    assert fit.status == "poor"
    assert fit.reason == reason
    assert fit.transform == Similarity()


def test_too_few_landmarks_is_poor():
    few = {n: BODY[n] for n in ("left_shoulder", "right_shoulder", "head", "left_ankle")}
    ref = landmarks(BODY)
    photo = landmarks(few)
    for name in ("head",):
        photo["points"][name][2] = 0.1  # low confidence: not usable
    fit = align(photo, ASPECT, ref, ASPECT, "front")
    assert fit.status == "poor"
    assert fit.reason == "too few landmarks"


def test_body_height():
    pts = canonical_points(landmarks(BODY), ASPECT)
    assert body_height(pts) == pytest.approx(0.82)


# --- side view ---


def side_points(direction: str) -> dict:
    """A side view facing left or right in the image, visible side = the camera side."""
    sign = -1 if direction == "left" else 1
    pts = {
        "nose": (0.5 + sign * 0.05, 0.15),
        "left_ear": (0.5, 0.14),
        "right_ear": (0.5, 0.14),
        "head": (0.5, 0.08),
    }
    for part, y in (("shoulder", 0.25), ("hip", 0.52), ("knee", 0.72), ("ankle", 0.9)):
        pts[f"left_{part}"] = (0.5, y)
        pts[f"right_{part}"] = (0.5, y)
    lm = landmarks(pts)
    hidden = "right" if direction == "left" else "left"
    for name in lm["points"]:
        if name.startswith(hidden) and "ear" not in name:
            lm["points"][name][2] = 0.4
    return lm


def test_facing_and_visible_side():
    assert facing(side_points("left")["points"]) == "left"
    assert facing(side_points("right")["points"]) == "right"
    assert visible_side(side_points("left")["points"]) == "left"
    assert needs_mirror(side_points("left"), side_points("right"))
    assert not needs_mirror(side_points("left"), side_points("left"))


def test_side_uses_one_side_only():
    lm = side_points("left")
    fit = align(lm, ASPECT, lm, ASPECT, "side")
    assert not any(n.startswith("right_") for n in fit.names)


def test_mirror_swaps_sides_and_flips_x():
    pts = canonical_points(landmarks({"left_ear": (0.3, 0.1)}, aspect=0.6), 0.6, mirror=True)
    assert set(pts) == {"right_ear"}
    assert pts["right_ear"][0] == pytest.approx(0.3)  # 0.6 - 0.3


# --- detector post-processing ---


def test_simcc_subpixel_decoding():
    bins = np.arange(200)
    for peak in (50.0, 80.3, 120.75):
        v = np.exp(-((bins - peak) ** 2) / (2 * 6.0**2))[None, None]
        loc, val = decode_simcc(v, subpixel=True)
        assert loc[0, 0] == pytest.approx(peak, abs=0.05)
        coarse, _ = decode_simcc(v, subpixel=False)
        assert coarse[0, 0] == round(peak)


def test_robust_mean_ignores_a_stray_estimate():
    values = np.array([[10.0, 10.0], [10.2, 9.9], [9.9, 10.1], [10.1, 10.0], [30.0, 30.0]])
    mean, spread = robust_mean(values, np.ones(5))
    assert mean == pytest.approx([10.05, 10.0], abs=0.1)
    assert spread < 0.3


def test_cpu_threads_follow_the_override_and_the_quota(monkeypatch, tmp_path):
    from app.pose import rtmpose

    monkeypatch.setenv("FLEX_THREADS", "3")
    assert rtmpose.cpu_threads() == 3
    monkeypatch.delenv("FLEX_THREADS")
    assert 1 <= rtmpose.cpu_threads() <= (__import__("os").cpu_count() or 1)
