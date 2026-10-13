import csv
import io
import zipfile

from tests.conftest import register
from tests.images import make_image


def jpeg():
    return ("p.jpg", make_image(), "image/jpeg")


def test_export_contains_photos_and_csv(client, data_dir):
    register(client)
    client.post(
        "/api/entries",
        data={"taken_on": "2024-03-01", "weight": "80", "bonus_label": "Flexed biceps!"},
        files={"front": jpeg(), "bonus": jpeg()},
    )
    client.post(
        "/api/entries", data={"taken_on": "2024-03-01", "note": "same day"}, files={"front": jpeg()}
    )
    client.post("/api/entries", data={"taken_on": "2024-04-01", "weight": "79.5"}, files={})

    response = client.get("/api/export")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert "flex-export-" in response.headers["content-disposition"]
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    assert sorted(archive.namelist()) == [
        "entries.csv",
        "flex-backup.json",
        "photos/2024-03-01_extra-flexed-biceps.jpg",
        "photos/2024-03-01_front-2.jpg",
        "photos/2024-03-01_front.jpg",
    ]
    rows = list(csv.DictReader(io.StringIO(archive.read("entries.csv").decode())))
    assert [(r["date"], r["weight_kg"], r["note"]) for r in rows] == [
        ("2024-03-01", "80.00", ""),
        ("2024-03-01", "", "same day"),
        ("2024-04-01", "79.50", ""),
    ]
    assert rows[0]["photos"] == "2024-03-01_front.jpg 2024-03-01_extra-flexed-biceps.jpg"
    assert rows[0]["weight_lb"] == "176.37"
    # The temporary archive is removed after sending.
    assert not list((data_dir / "tmp").glob("*.zip"))


def test_export_is_per_user(client):
    register(client, "alice")
    client.post("/api/entries", data={"taken_on": "2024-03-01"}, files={"front": jpeg()})
    client.cookies.clear()
    register(client, "bob")
    archive = zipfile.ZipFile(io.BytesIO(client.get("/api/export").content))
    assert archive.namelist() == ["entries.csv", "flex-backup.json"]


def test_export_requires_login(client):
    assert client.get("/api/export").status_code == 401
