"""The multi-slot grid export (grid.png) and sheet.png by dates."""

import io

from PIL import Image

from app.alignment.geometry import Similarity
from tests.conftest import register
from tests.test_reminders_exports import fake, textured_jpeg  # noqa: F401 (fake is a fixture)

DAYS = ("2024-01-01", "2024-02-01", "2024-03-01")


def seed(client, fake):  # noqa: F811
    register(client)
    fake(*[Similarity()] * 9)
    ids = []
    for i, day in enumerate(DAYS):
        files = {"front": textured_jpeg(), "side": textured_jpeg()}
        if i != 1:
            files["back"] = textured_jpeg()  # the middle session has no back photo
        entry = client.post("/api/entries", data={"taken_on": day, "weight": "80"}, files=files)
        ids.append(entry.json()["id"])
    client.patch(f"/api/entries/{ids[0]}", json={"waist_cm": 82, "conditions": "morning_fasted"})
    return ids


def test_grid_by_ids_and_dates_stays_under_max_width(client, fake):  # noqa: F811
    ids = seed(client, fake)
    response = client.get(
        "/api/export/grid.png",
        params={"entries": f"{ids[2]},2024-01-01,{DAYS[1]}", "max_width": 900},
    )
    assert response.status_code == 200, response.text
    assert "2024-01-01-to-2024-03-01" in response.headers["content-disposition"]
    image = Image.open(io.BytesIO(response.content))
    assert image.width <= 900
    assert image.height > image.width / 3  # three rows (front, back, side)


def test_grid_slots_and_limits(client, fake):  # noqa: F811
    ids = seed(client, fake)
    one_row = client.get(
        "/api/export/grid.png", params={"entries": f"{ids[0]},{ids[1]}", "slots": "front"}
    )
    three_rows = client.get("/api/export/grid.png", params={"entries": f"{ids[0]},{ids[1]}"})
    a = Image.open(io.BytesIO(one_row.content))
    b = Image.open(io.BytesIO(three_rows.content))
    assert a.height < b.height
    # Photos together never taller than max_width (default 1600), captions and footer aside.
    assert b.height < 1600 + 400 and max(a.width, b.width) <= 1600

    assert client.get("/api/export/grid.png", params={"entries": "2023-05-05"}).status_code == 404
    assert client.get("/api/export/grid.png", params={"entries": "x"}).status_code == 422
    bad_slot = client.get("/api/export/grid.png", params={"entries": str(ids[0]), "slots": "top"})
    assert bad_slot.status_code == 422
    wide = client.get("/api/export/grid.png", params={"entries": str(ids[0]), "max_width": 9000})
    assert wide.status_code == 422
    too_many = ",".join([str(ids[0])] * 3 + [f"2024-0{m}-01" for m in (1, 2, 3)])
    assert client.get("/api/export/grid.png", params={"entries": too_many}).status_code == 200
    no_photo = client.post("/api/entries", data={"taken_on": "2024-04-01"}).json()["id"]
    assert client.get("/api/export/grid.png", params={"entries": str(no_photo)}).status_code == 422


def test_grid_is_private(client, fake):  # noqa: F811
    ids = seed(client, fake)
    client.cookies.clear()
    register(client, "bob")
    assert client.get("/api/export/grid.png", params={"entries": str(ids[0])}).status_code == 404
    # A date only ever looks at the caller's own sessions.
    assert client.get("/api/export/grid.png", params={"entries": DAYS[0]}).status_code == 404


def test_sheet_by_dates(client, fake):  # noqa: F811
    seed(client, fake)
    by_dates = client.get("/api/export/sheet.png", params={"dates": ",".join(DAYS), "slot": "side"})
    assert by_dates.status_code == 200
    assert "2024-01-01-to-2024-03-01" in by_dates.headers["content-disposition"]
    neither = client.get("/api/export/sheet.png")
    assert neither.status_code == 422
    both = client.get("/api/export/sheet.png", params={"ids": "1,2", "dates": DAYS[0]})
    assert both.status_code == 422
