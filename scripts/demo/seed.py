"""Fill a Flex server with the mannequin series (scripts/demo/mannequin.py): one account,
one entry per session with its photos, weight, body fat and waist, and two phases.

    python scripts/demo/seed.py DEMO_DIR [--url http://127.0.0.1:8000] [--user demo]

The account is created if registration is open, else signed in to. Waits until every
photo is aligned. Needs httpx (in the backend requirements).
"""

import argparse
import csv
import time
from pathlib import Path

try:
    import httpx2 as httpx
except ImportError:
    import httpx

SLOTS = ("front", "back", "side")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("demo", type=Path)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--user", default="demo")
    parser.add_argument("--password", default="demo-password")
    args = parser.parse_args()

    client = httpx.Client(base_url=args.url, timeout=120)
    credentials = {"username": args.user, "password": args.password}
    if client.post("/api/auth/register", json=credentials).status_code != 201:
        client.post("/api/auth/login", json=credentials).raise_for_status()

    with (args.demo / "metrics.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for i, row in enumerate(rows):
        day = row["date"]
        files = {
            slot: (
                f"{day}.jpg",
                (args.demo / slot / f"{day}.jpg").read_bytes(),
                "image/jpeg",
            )
            for slot in SLOTS
            if (args.demo / slot / f"{day}.jpg").is_file()
        }
        data = {"taken_on": day, "weight": row["weight_kg"], "unit": "kg"}
        entry = client.post("/api/entries", data=data, files=files)
        entry.raise_for_status()
        patch = {
            "body_fat_pct": float(row["body_fat_pct"]),
            "waist_cm": float(row["waist_cm"]),
        }
        if i == 0:
            patch["phase"] = "cut"
        elif i == round(len(rows) * 0.55):
            patch["phase"] = "bulk"
        client.patch(
            f"/api/entries/{entry.json()['id']}", json=patch
        ).raise_for_status()
        print("added", day, flush=True)

    for _ in range(200):
        slots = client.get("/api/timeline/slots").json()
        items = [
            item
            for s in slots
            for item in client.get(
                "/api/timeline",
                params={
                    "slot": s["slot"],
                    **({"label": s["label"]} if s["label"] else {}),
                },
            ).json()["items"]
        ]
        if not any(i["align_status"] == "pending" for i in items):
            break
        time.sleep(3)
    counts: dict[str, int] = {}
    for item in items:
        counts[item["align_status"]] = counts.get(item["align_status"], 0) + 1
    print("alignment:", counts)


if __name__ == "__main__":
    main()
