# TODO

State on 2026-10-13. The `0.8.0` work below is committed but not yet released (versions still say 0.7.1).

## Done in this batch (committed, needs a browser check)

**Backend (tested, 156 tests pass):**
- Tape measurements (waist, chest, arm, thigh, in cm) and phases (bulk, cut, maintain, recovery) on entries, through one Alembic migration.
- Framing hints per timeline item: farther, closer, tilted, left, right, proportions, head or feet at the edge.
- Reminder `usual_hour`.
- ZIP import dates taken from file names when a photo has no EXIF.
- Daily SQLite snapshots in `DATA_DIR/backups`, keeping `BACKUP_KEEP` (7) of them; listed at `GET /api/admin/backups`.
- Year in review image: `GET /api/export/recap.png`.
- Contact sheet share links: `POST /api/shares` with `photo_ids`.

**Frontend (typechecks and builds, NOT yet checked in a browser):**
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

1. **Browser check of everything above.** Use the `ui-checker` agent, or the Playwright scripts in the session scratchpad, which don't survive the session, so rewrite them if needed. Check in particular:
   - the hero edit form layout (4-column grid);
   - the phase chip inside the h1;
   - the framing line wording;
   - the difference mode;
   - the recap image layout (`render.recap`).
2. Admin page: list `GET /api/admin/backups`. The API helper `api.adminBackups` exists; the UI does not.
3. Docs:
   - README: features list, `BACKUP_KEEP` env var, backups paragraph;
   - SPEC: measurements, phases, framing, recap, backups, difference, ghost;
   - `.env.example`: `BACKUP_KEEP`.
4. Bump to 0.8.0 (`backend/app/__init__.py`, `backend/pyproject.toml`, `frontend/package.json`) and commit.
5. Deploy:
   - smoke-test the backend image locally first: `MSYS_NO_PATHCONV=1 docker run -d -e DATA_DIR=/tmp/data flex-backend:X`, then `/api/health`;
   - check `.sh` files and Dockerfiles have no CRLF;
   - then run `scripts/deploy.ps1 -Stage`; the user types the sudo command.
6. **Design pass** (asked by the user: "still looking a bit cheap"):
   - run a design and UI review agent on the running app (screenshots in light and dark);
   - apply its improvements without asking: typography scale, spacing rhythm, header, cards, empty states, dialogs, buttons and chips consistency, photo stage framing, the compare page.
7. Mobile app: follow `docs/MOBILE.md`.

## Production

- Prod was broken by 0.7.0 (CRLF in `docker-entrypoint.sh`). 0.7.1 fixes it and is **staged** on the server; the user must run the sudo `docker compose up -d flex-backend flex`.
- Still open from earlier: the user may add the SQLite DB to their backup script. The new daily snapshots in `data/backups` make the plain tar safe.
- Share links need `SHARE_LINKS_ENABLED=true` in the compose file (not set).

## Dropped on purpose

- Approximate body measurements from height: pose landmarks are joint centres, so their distances are skeletal and do not change with muscle or fat. A curve would be flat and misleading. The tape measurements replace it.
