"""Photo files on disk: DATA_DIR/photos/<user_id>/<file_id>_<variant>.jpg.

A new file_id (uuid4) is used for every upload, so a stored file never changes and can be
cached forever by the owner's browser.
"""

import os
import shutil
import uuid
from pathlib import Path

from app.config import get_settings
from app.imaging import VARIANTS

# Files computed from a photo after upload, stored next to its variants (same file id).
DERIVED = ("mask",)


def user_dir(user_id: int) -> Path:
    return get_settings().photos_dir / str(int(user_id))


def variant_path(user_id: int, file_id: str, variant: str) -> Path:
    if variant not in VARIANTS and variant not in DERIVED:
        raise ValueError(f"Unknown variant: {variant}")
    # file_id is always a uuid we generated; parse it to rule out path tricks.
    return user_dir(user_id) / f"{uuid.UUID(file_id)}_{variant}.jpg"


def save_variants(user_id: int, variants: dict[str, bytes]) -> str:
    file_id = str(uuid.uuid4())
    directory = user_dir(user_id)
    directory.mkdir(parents=True, exist_ok=True)
    try:
        for name, data in variants.items():
            final = variant_path(user_id, file_id, name)
            tmp = final.with_suffix(".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, final)
    except OSError:
        delete_variants(user_id, file_id)
        raise
    return file_id


def delete_variants(user_id: int, file_id: str) -> None:
    for name in (*VARIANTS, *DERIVED):
        path = variant_path(user_id, file_id, name)
        path.unlink(missing_ok=True)
        path.with_suffix(".tmp").unlink(missing_ok=True)


def delete_user_files(user_id: int) -> None:
    shutil.rmtree(user_dir(user_id), ignore_errors=True)
    shutil.rmtree(get_settings().imports_dir / str(int(user_id)), ignore_errors=True)
    shutil.rmtree(get_settings().data_dir / "exports" / str(int(user_id)), ignore_errors=True)
