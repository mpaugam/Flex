"""GET /api/entries with a date range, and the raw trends for analysis."""

import pytest

from tests.conftest import register


@pytest.fixture
def alice(client):
    register(client, "alice")
    rows = [
        (
            "2026-10-01",
            {"weight": 80, "unit": "kg", "waist_cm": 86, "conditions": "morning_fasted"},
        ),
        (
            "2026-10-08",
            {"weight": 79.4, "unit": "kg", "waist_cm": 88.5, "conditions": "post_workout"},
        ),
        ("2026-10-15", {"waist_cm": 85, "skinfold_thigh_mm": 14, "conditions": "morning_fasted"}),
        ("2026-10-22", {"weight": 78.6, "unit": "kg", "conditions": "morning_fasted"}),
    ]
    for day, numbers in rows:
        entry = client.post("/api/entries", data={"taken_on": day}).json()["id"]
        assert client.patch(f"/api/entries/{entry}", json=numbers).status_code == 200
    return client


def test_entries_date_range(alice):
    days = lambda **p: [e["taken_on"] for e in alice.get("/api/entries", params=p).json()]  # noqa: E731
    assert days() == ["2026-10-01", "2026-10-08", "2026-10-15", "2026-10-22"]
    assert days(**{"from": "2026-10-08", "to": "2026-10-15"}) == ["2026-10-08", "2026-10-15"]
    assert days(**{"from": "2026-10-16"}) == ["2026-10-22"]
    assert alice.get("/api/entries", params={"from": "October"}).status_code == 422


def test_trends_changes_since_previous_and_first(alice):
    data = alice.get("/api/trends.json").json()
    assert data["units"]["tape"] == "cm"
    rows = data["entries"]
    assert [r["taken_on"] for r in rows] == ["2026-10-01", "2026-10-08", "2026-10-15", "2026-10-22"]
    assert rows[0]["change_since_previous"] == {} and rows[0]["change_since_first"] == {}
    assert rows[1]["change_since_previous"] == {"weight_kg": -0.6, "waist_cm": 2.5}
    # 15 Oct has no weight; 22 Oct compares with the latest weight, 8 Oct.
    assert "weight_kg" not in rows[2]["values"]
    assert rows[3]["change_since_previous"] == {"weight_kg": -0.8}
    assert rows[3]["change_since_first"] == {"weight_kg": -1.4}
    assert rows[2]["values"]["skinfold_thigh_mm"] == 14


def test_trends_filtered_on_conditions_and_range(alice):
    fasted = alice.get("/api/trends.json", params={"conditions": "morning_fasted"}).json()[
        "entries"
    ]
    assert [r["taken_on"] for r in fasted] == ["2026-10-01", "2026-10-15", "2026-10-22"]
    # The post workout waist (88.5) is left out of the comparison.
    assert fasted[1]["change_since_previous"]["waist_cm"] == -1.0
    ranged = alice.get("/api/trends.json", params={"from": "2026-10-08"}).json()["entries"]
    assert ranged[0]["change_since_first"] == {}  # the first of the range
    assert alice.get("/api/trends.json", params={"conditions": "evening"}).status_code == 422


def test_trends_with_a_read_token_only_own_data(alice):
    token = alice.post("/api/auth/tokens", json={"name": "a", "scopes": ["read"]}).json()["token"]
    alice.cookies.clear()
    register(alice, "bob")
    alice.post("/api/entries", data={"taken_on": "2026-11-01", "weight": "90"})
    alice.cookies.clear()
    rows = alice.get("/api/trends.json", headers={"Authorization": f"Bearer {token}"}).json()
    assert len(rows["entries"]) == 4
    assert all(r["taken_on"] < "2026-11-01" for r in rows["entries"])
