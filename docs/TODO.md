# TODO

State on 2026-10-13. 0.8.1 (0.8.0 + design pass) is staged on the server, smoke-tested, not started. Android app 0.1 builds (debug APK).

## Done in 0.8.0

**Backend (tested, 156 tests pass):**
- Tape measurements (waist, chest, arm, thigh, in cm) and phases (bulk, cut, maintain, recovery) on entries, through one Alembic migration.
- Framing hints per timeline item: farther, closer, tilted, left, right, proportions, head or feet at the edge.
- Reminder `usual_hour`.
- ZIP import dates taken from file names when a photo has no EXIF.
- Daily SQLite snapshots in `DATA_DIR/backups`, keeping `BACKUP_KEEP` (7) of them; listed at `GET /api/admin/backups`.
- Year in review image: `GET /api/export/recap.png`.
- Contact sheet share links: `POST /api/shares` with `photo_ids`.

**Frontend (checked in the browser, no console error):**
- New `Hero.tsx`:
  - phase chip next to the date;
  - measurements in the metrics line;
  - edit form with every measure and the phase;
  - waist change;
  - framing tips line.
- Ghost toggle in the viewer: the previous photo is overlaid at 35%.
- Phase bands on the scrubber and in Trends.
- Trends metrics: waist, chest, arm, thigh.
- Compare: "Difference" mode.
- Export menu: "Year in review…" and a share link for contact sheets.
- Bell: "your sessions are around 9 am".

## Next steps

1. The user starts 0.8.1 (sudo `docker compose up -d flex-backend flex`). The migration was checked on a copy of the real database.
2. Android app (see `mobile/README.md` and `docs/MOBILE.md`):
   - test on the phone over Tailscale (debug APK in `mobile/app/build/outputs/apk/debug/`);
   - then add weight and measurements, compare (wipe), reminders (WorkManager + `usual_hour`), framing hints right after upload, release signing.
3. Small leftovers from the design review: a hard-coded "(now …)" string in `ReviewPage.tsx` should move to `strings.ts`.

## Production

- 0.7.1 runs in prod (fixed the 0.7.0 CRLF outage). 0.8.1 is staged.
- Still open from earlier: the user may add the SQLite DB to their backup script. The new daily snapshots in `data/backups` make the plain tar safe.
- Share links need `SHARE_LINKS_ENABLED=true` in the compose file (not set).

## Dropped on purpose

- Approximate body measurements from height: pose landmarks are joint centres, so their distances are skeletal and do not change with muscle or fat. A curve would be flat and misleading. The tape measurements replace it.
