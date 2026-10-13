"""Download the pose models from OpenMMLab and verify them.

    python scripts/fetch_models.py [models_dir]

Runs at Docker build time (never at runtime: the app makes no third-party calls). Every
archive is checked against a pinned SHA-256 before anything is extracted, and the extracted
model is checked too. All models are Apache 2.0 (OpenMMLab RTMPose and YOLOX, U^2-Net).
"""

import hashlib
import sys
import urllib.request
import zipfile
from pathlib import Path

BASE = "https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/"
MODELS = {
    "rtmpose-x-halpe26-384x288.onnx": {
        "url": BASE + "rtmpose-x_simcc-body7_pt-body7-halpe26_700e-384x288-7fb6e239_20230606.zip",
        "zip_sha256": "0c33d9ba030e7011686e6a7f48fd85df383378216f2f5765ae389c1828685e68",
        "sha256": "21bdaefd1a9b7934160987e754d8eca191bc44cccbfa3ba2ef71142c6dd05a9a",
    },
    # Person segmentation for the background blur: U^2-Net human seg (Apache 2.0), a plain
    # .onnx file (no archive), published with rembg.
    "u2net-human-seg.onnx": {
        "url": "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net_human_seg.onnx",
        "sha256": "01eb6a29a5c4d8edb30b56adad9bb3a2a0535338e480724a213e0acfd2d1c73c",
    },
    "yolox-m-humanart.onnx": {
        "url": BASE + "yolox_m_8xb8-300e_humanart-c2c7a14a.zip",
        "zip_sha256": "a000224fd8ba283202bc62d4a5fcdfe353adb9f468777dbac1ea2ada2093adde",
        "sha256": "3dea6513388889f0fff4b77bf7a26013600321b9eb9ceb0e9a400a82572f5f23",
    },
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(name: str, spec: dict, target_dir: Path) -> None:
    target = target_dir / name
    if target.exists() and sha256(target) == spec["sha256"]:
        print(f"{name}: present and verified")
        return
    if "zip_sha256" not in spec:  # a bare model file
        tmp = target.with_suffix(".part")
        print(f"{name}: downloading {spec['url']}")
        urllib.request.urlretrieve(spec["url"], tmp)  # noqa: S310 (pinned https URL)
        if sha256(tmp) != spec["sha256"]:
            tmp.unlink()
            sys.exit(f"{name}: model checksum mismatch, refusing to use it")
        tmp.replace(target)
        print(f"{name}: ok")
        return
    archive = target_dir / (name + ".zip.part")
    print(f"{name}: downloading {spec['url']}")
    urllib.request.urlretrieve(spec["url"], archive)  # noqa: S310 (pinned https URL)
    try:
        if sha256(archive) != spec["zip_sha256"]:
            sys.exit(f"{name}: archive checksum mismatch, refusing to use it")
        with zipfile.ZipFile(archive) as z:
            member = next(m for m in z.namelist() if m.endswith("/end2end.onnx"))
            tmp = target.with_suffix(".part")
            with z.open(member) as src, tmp.open("wb") as dst:
                while chunk := src.read(1 << 20):
                    dst.write(chunk)
        if sha256(tmp) != spec["sha256"]:
            tmp.unlink()
            sys.exit(f"{name}: model checksum mismatch, refusing to use it")
        tmp.replace(target)
        print(f"{name}: ok")
    finally:
        archive.unlink(missing_ok=True)


def main() -> None:
    target_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parents[1] / "models"
    target_dir.mkdir(parents=True, exist_ok=True)
    for name, spec in MODELS.items():
        fetch(name, spec, target_dir)


if __name__ == "__main__":
    main()
