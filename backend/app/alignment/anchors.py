"""Which keypoints anchor the fit, per slot, and how much each one is trusted.

Only rigid parts: head, trunk joints, legs and feet. Never elbows or wrists (arms move,
especially in the bonus pose). The priors are starting values; tune them in the alignment
lab with measured residuals.
"""

HEAD = ("head", "nose", "left_eye", "right_eye", "left_ear", "right_ear")

# Prior trust per keypoint (multiplied by the detector confidence).
PRIOR = {
    "head": 0.6,
    "nose": 0.5,
    "left_eye": 0.4,
    "right_eye": 0.4,
    "left_ear": 0.4,
    "right_ear": 0.4,
    "neck": 0.5,
    "left_shoulder": 0.8,
    "right_shoulder": 0.8,
    "left_hip": 0.8,
    "right_hip": 0.8,
    "hip": 0.5,
    "left_knee": 0.8,
    "right_knee": 0.8,
    "left_ankle": 1.0,
    "right_ankle": 1.0,
    "left_heel": 0.8,
    "right_heel": 0.8,
    "left_big_toe": 0.6,
    "right_big_toe": 0.6,
    "left_small_toe": 0.4,
    "right_small_toe": 0.4,
}

# Alternative weightings compared in the alignment lab.
PRIORS = {
    "default": PRIOR,
    "uniform": dict.fromkeys(PRIOR, 1.0),
    # The torso is where body changes are compared: its scale must be the faithful one.
    "torso": {
        **dict.fromkeys(PRIOR, 0.3),
        "neck": 1.0,
        "left_shoulder": 1.0,
        "right_shoulder": 1.0,
        "left_hip": 1.0,
        "right_hip": 1.0,
        "hip": 0.5,
        "left_knee": 0.4,
        "right_knee": 0.4,
        "left_ankle": 0.4,
        "right_ankle": 0.4,
        "left_small_toe": 0.1,
        "right_small_toe": 0.1,
    },
}

FRONT_BACK = tuple(PRIOR)
# Bonus: arms are posed and legs may be too; keep the head and trunk only.
BONUS = (*HEAD, "neck", "left_shoulder", "right_shoulder", "left_hip", "right_hip", "hip")
SIDE_BODY = ("shoulder", "hip", "knee", "ankle", "heel", "big_toe", "small_toe", "ear", "eye")

MIN_SCORE = 0.3


def facing(points: dict[str, list[float]]) -> str | None:
    """Side photos: 'left' if the nose is left of the ears in the image, else 'right'."""
    nose = points.get("nose")
    ears = [points[n] for n in ("left_ear", "right_ear") if n in points]
    ears = [e for e in ears if e[2] >= MIN_SCORE]
    if not nose or nose[2] < MIN_SCORE or not ears:
        return None
    ear_x = sum(e[0] for e in ears) / len(ears)
    return "left" if nose[0] < ear_x else "right"


def visible_side(points: dict[str, list[float]]) -> str:
    """Side photos: the body side facing the camera has the higher total confidence."""
    left = sum(points[f"left_{p}"][2] for p in SIDE_BODY if f"left_{p}" in points)
    right = sum(points[f"right_{p}"][2] for p in SIDE_BODY if f"right_{p}" in points)
    return "left" if left >= right else "right"


def anchor_names(slot: str, points: dict[str, list[float]]) -> tuple[str, ...]:
    if slot == "bonus":
        return BONUS
    if slot == "side":
        side = visible_side(points)
        return ("head", "nose", "neck", "hip", *(f"{side}_{p}" for p in SIDE_BODY))
    return FRONT_BACK


# Fixed set used to measure how much a photo moves against its neighbours once aligned
# (what the eye sees when scrubbing), whatever anchors the fit used.
JUMP_POINTS = (
    "head",
    "neck",
    "left_shoulder",
    "right_shoulder",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
    "left_heel",
    "right_heel",
)
