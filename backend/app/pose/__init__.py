"""Pose detection. Detectors return named keypoints, never model-specific indices."""

import os

# onnxruntime (1.30+) sends usage telemetry to Microsoft, initialised as soon as the module
# is imported. The app makes no third-party calls, so switch it off before any import.
os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")
