"""Tape measurements (left and right), skinfolds and conditions: stored, validated, exported,
backed up and restored."""

import csv
import io
import zipfile

import pytest

from tests.conftest import register
from tests.test_restore import _restore

ALL = {
    "waist_cm": 80,
    "chest_cm": 100,
    "neck_cm": 38,
    "shoulders_cm": 120,
    "hips_cm": 95,
    "abdomen_cm": 85,
    "arm_cm": 35,
    "arm_left_cm": 35.5,
    "arm_right_cm": 36,
    "forearm_left_cm": 29,
    "forearm_right_cm": 29.5,
    "thigh_cm": 58,
    "thigh_left_cm": 57,
    "thigh_right_cm": 57.5,
    "calf_left_cm": 38,
    "calf_right_cm": 38.5,
    "skinfold_abdominal_mm": 18,
    "skinfold_suprailiac_mm": 12.5,
    "skinfold_thigh_mm": 15,
}


@pytest.fixture
def alice(client):
    register(client, "alice")
    return client


def new_entry(client, day="2026-10-01") -> int:
    return client.post("/api/entries", data={"taken_on": day}).json()["id"]


def test_every_measurement_and_conditions_round_trip(alice):
    entry = new_entry(alice)
    response = alice.patch(f"/api/entries/{entry}", json={**ALL, "conditions": "morning_fasted"})
    assert response.status_code == 200, response.text
    body = alice.get(f"/api/entries/{entry}").json()
    for name, value in ALL.items():
        assert body[name] == value
    assert body["conditions"] == "morning_fasted"

    cleared = alice.patch(f"/api/entries/{entry}", json={"calf_left_cm": None, "conditions": None})
    assert cleared.json()["calf_left_cm"] is None
    assert cleared.json()["conditions"] is None
    assert cleared.json()["calf_right_cm"] == 38.5  # untouched


@pytest.mark.parametrize(
    "patch",
    [
        {"neck_cm": 5},
        {"calf_left_cm": 250},
        {"skinfold_thigh_mm": 0},
        {"skinfold_abdominal_mm": 400},
        {"waist_cm": 1000},
        {"conditions": "after_dinner"},
    ],
)
def test_out_of_range_values_are_refused(alice, patch):
    entry = new_entry(alice)
    assert alice.patch(f"/api/entries/{entry}", json=patch).status_code == 422


def test_side_not_specified_values_stay(alice):
    entry = new_entry(alice)
    alice.patch(f"/api/entries/{entry}", json={"arm_cm": 35, "thigh_cm": 58})
    body = alice.get(f"/api/entries/{entry}").json()
    assert body["arm_cm"] == 35 and body["arm_left_cm"] is None and body["arm_right_cm"] is None


def test_csv_and_backup_carry_the_new_fields(client):
    register(client, "alice")
    entry = new_entry(client)
    client.patch(f"/api/entries/{entry}", json={**ALL, "conditions": "post_workout"})
    backup = client.get("/api/export").content
    with zipfile.ZipFile(io.BytesIO(backup)) as archive:
        rows = list(csv.DictReader(io.StringIO(archive.read("entries.csv").decode("utf-8"))))
    assert rows[0]["calf_right_cm"] == "38.5"
    assert rows[0]["skinfold_suprailiac_mm"] == "12.5"
    assert rows[0]["conditions"] == "post_workout"

    client.cookies.clear()
    register(client, "bob")
    job = _restore(client, backup)
    assert job["state"] == "done", job
    restored = client.get("/api/entries").json()[0]
    for name, value in ALL.items():
        assert restored[name] == value
    assert restored["conditions"] == "post_workout"
