"""Raw numbers for analysis: every entry's measures with their change since the previous entry
and since the first one of the range. No smoothing; always kg, cm, mm and %, whatever the
user's display units, so a script never has to convert."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import read_user
from app.models import User
from app.routers.entries import entries_between
from app.schemas import MEASUREMENTS, Conditions

router = APIRouter(prefix="/api", tags=["entries"])

NUMBERS = ("weight_kg", "body_fat_pct", *MEASUREMENTS)


def _round(value: float) -> float:
    return round(value, 2)


@router.get("/trends.json")
def trends(
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    conditions: Conditions | None = None,
    user: User = Depends(read_user),
    db: Session = Depends(get_db),
):
    """One row per entry of the range (oldest first), only the measures it has. A change is
    against the latest earlier entry of the range that has that measure; with conditions, only
    entries taken in those conditions count, so a fasted waist is compared with fasted ones."""
    entries = [
        e
        for e in entries_between(db, user, from_, to)
        if conditions is None or e.conditions == conditions
    ]
    first: dict[str, float] = {}
    previous: dict[str, float] = {}
    rows = []
    for entry in entries:
        values = {n: v for n in NUMBERS if (v := getattr(entry, n)) is not None}
        rows.append(
            {
                "id": entry.id,
                "taken_on": entry.taken_on.isoformat(),
                "conditions": entry.conditions,
                "phase": entry.phase,
                "photos": sorted(p.slot.value for p in entry.photos),
                "values": values,
                "change_since_previous": {
                    n: _round(v - previous[n]) for n, v in values.items() if n in previous
                },
                "change_since_first": {
                    n: _round(v - first[n]) for n, v in values.items() if n in first
                },
            }
        )
        for name, value in values.items():
            first.setdefault(name, value)
            previous[name] = value
    return {
        "units": {"weight": "kg", "body_fat": "%", "tape": "cm", "skinfolds": "mm"},
        "from": from_.isoformat() if from_ else None,
        "to": to.isoformat() if to else None,
        "conditions": conditions,
        "entries": rows,
    }
