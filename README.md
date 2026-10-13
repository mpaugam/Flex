# Flex

Self-hosted, multi-user web app to track body changes with photos.

Each entry holds up to four photos (front, back, side and one extra pose), a weight, an optional body fat percentage and a date. Photos are aligned automatically on the skeleton (head, shoulders, hips, knees, feet), so scrubbing through the timeline shows only the body changing, not the camera.

> **Status: beta, desktop first.** Everything below works and is used on real photo histories. The phone layout is basic for now, and there is no installable app (PWA) yet.

## Features

- **Timeline viewer**: the four slots side by side, all panels the same size with the body at the same place, a Google Photos style scrubber, keyboard and mouse wheel navigation, optional guide lines (head, shoulders, hips, knees, feet), weight and body fat trends.
- **Automatic alignment** with a quality status per photo (Aligned, Check alignment, Adjusted by hand) and a **review page** for the photos that need a look, which also suggests the best reference photo.
- **Adjust dialog**: move, scale and rotate by hand against a ghost of the reference, flicker toggle, or drag the detected joints to fix a misdetection and let the alignment recompute.
- **Compare** two dates with a wipe or blend, and **export** a before/after image, a contact sheet of any dates, a timelapse (GIF or MP4, time per photo of your choice) or a read-only share link with an expiry, each with an optional face blur.
- **Import a ZIP** of an existing photo history: you see each photo and choose Front, Back, Side or Extra; photos of the same day become one entry.
- Add or replace a single photo, or a session's weight, body fat and tape measurements (waist, chest, arm, thigh), straight from the viewer. Mark training **phases** (bulk, cut, maintain, recovery): they show on the timeline and in the trends.
- **Framing check**: each photo says how it was shot compared with the reference (farther, closer, tilted, off-centre, feet cut), so the next session is better. A **ghost** of the previous photo and a **difference** mode in Compare show what changed.
- **Year in review** image, contact sheets of any dates, timelapses with the Flex wordmark.
- **Export all your data** (ZIP of photos and a CSV of entries), photo reminders (a bell in the header), kg or lb, light and dark themes, an admin screen (registration, accounts), optional single sign-on (OIDC).

## Principles

- **Your photos stay on your server.** No third-party calls, no analytics, no external fonts or CDNs. Photos are only served to their owner, after an ownership check. Uploaded photos are re-encoded without metadata (EXIF, GPS, XMP, colour profiles are dropped).
- **Alignment on rigid anchors, never on the silhouette.** The body is supposed to change; an algorithm that maximises silhouette overlap would hide exactly what you want to see.
- **Open models only.** Pose detection uses Apache 2.0 models (RTMPose and YOLOX from OpenMMLab) run locally on the CPU. They are downloaded and checksum-verified when the Docker image is built, so the backend image is about 1.2 GB. Detection runs in the background after an upload: about 2 seconds per photo on a desktop CPU, about 5 seconds with 4 cores.
- **No distortion.** Photos are only moved, scaled and rotated, never warped. A change of camera height or distance cannot be undone without distorting the body, so Flex tells you when it detects one instead.

## Quick start

Requirements: Docker with the compose plugin.

```sh
git clone https://github.com/mpaugam/Flex.git flex
cd flex
cp .env.example .env   # optional, every setting has a default
docker compose up -d --build
```

Open http://localhost:8080. **The first account you create becomes the administrator.** The admin can close registration afterwards.

Already have progress photos? Use **Add entry → Import a ZIP**.

## Configuration

All settings are environment variables, read from `.env` next to `docker-compose.yml`.

| Variable | Default | Description |
|---|---|---|
| `FLEX_BIND` | `127.0.0.1` | Interface the web app listens on. Keep the default behind a reverse proxy. |
| `FLEX_PORT` | `8080` | Port the web app listens on. |
| `FLEX_TRUSTED_PROXY` | `127.0.0.1/32` | Address or network of your reverse proxy. The client address it forwards is then used for rate limiting; from anyone else, the forwarded address is ignored. |
| `SECRET_KEY` | generated | Signs session tokens. If empty, a random key is created once and kept in the data volume. |
| `COOKIE_SECURE` | `false` | Set to `true` when served over HTTPS. |
| `SESSION_DAYS` | `30` | Session lifetime. |
| `ALLOW_REGISTRATION` | `true` | Default for "registration open". The first account can always register. Once the admin changes it in the app, the app setting wins. |
| `MAX_UPLOAD_MB` | `25` | Maximum size of one uploaded photo. |
| `MAX_IMPORT_MB` | `2048` | Maximum size of a ZIP archive imported at once. |
| `MAX_IMPORT_FILES` | `1000` | Maximum number of photos in one ZIP archive. |
| `SHARE_LINKS_ENABLED` | `false` | Allow read-only public share links with an expiry. |
| `BACKUP_KEEP` | `7` | Daily database snapshots kept in the data folder (`backups/`). `0` turns them off. |
| `FLEX_THREADS` | CPU quota | Threads used by pose detection. By default, the container's CPU limit (`cpus:`), else every core. |
| `PUBLIC_URL` | | Public URL of the app, needed for single sign-on redirects. |
| `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` | | Optional OpenID Connect login. Enabled only when all three are set. Redirect URI: `<PUBLIC_URL>/api/auth/oidc/callback`. |
| `OIDC_SCOPES` | `openid profile` | Scopes requested from the OIDC provider. |

## Deployment and security

- Put Flex behind a reverse proxy that terminates HTTPS (Caddy, Traefik, nginx), then set `COOKIE_SECURE=true`. Body photos are sensitive: do not expose the app over plain HTTP.
- The backend is not published; only the frontend container listens, on `127.0.0.1` by default.
- Login rate limiting is minimal (per process, in memory) and keyed on the client address: set `FLEX_TRUSTED_PROXY` when Flex sits behind a reverse proxy. Add rate limiting or fail2ban at the reverse proxy if the app is reachable from the internet.
- Share links are off by default. When enabled, they only work where the app is reachable: a link made on a home network does not open from outside.
- Containers run as non-root users. Pose detection is CPU heavy while it runs; a `cpus:` limit on the backend keeps the host responsive.

### Adding Flex to an existing compose stack

If you already run a `docker-compose.yml` with other services, `deploy/compose.shared-example.yml` shows the two services to add (backend with a bind-mounted data folder owned by the container user, frontend with `FLEX_API_HOST` pointing to the backend service). `scripts/deploy.ps1` builds both images locally, copies them to the host over SSH and loads them; see the comments at the top of the script and `deploy/deploy.local.example.json`.

## Taking good photos

Alignment fixes position, scale and tilt, but it cannot fix a change of perspective. The setup below matters more than any algorithm. Measured on a real series: the alignment itself is accurate to a few hundredths of a percent of body height, while a different camera height alone changed the apparent leg length by up to 18%.

1. **Same camera height, level.** This matters most. Lens at about chest to navel height, phone parallel to the floor (not tilted up or down). Mark the height (a book stack, a tripod setting) and reuse it.
2. **Same place, same distance.** Put tape marks on the floor for your feet and for the camera.
3. **Stable phone.** A tripod or the phone leaned on something stable, with the self-timer.
4. **Whole body in frame**, with some margin above the head and below the feet.
5. **Same light, same time of day.** Ideally the same room light, not a window that changes with the weather.
6. **Fitted clothing**, the same kind every time, so the joints are easy to detect.
7. **Same poses.** Arms slightly away from the body, feet on the tape marks with the same spacing, face the camera squarely (or exactly sideways for the side photo, always facing the same way).

## Backup and restore

All data (database and photos) lives in `/data` inside the backend container: the `flex-data` Docker volume with the default compose file. Every day Flex writes a consistent snapshot of the database in `/data/backups/` (the last `BACKUP_KEEP` are kept), so a plain copy of the data folder, even while the app runs, always holds a good database; listed on the Admin page. Copying the folder elsewhere is up to you.

- **Consistent copy:** stop the stack, copy the volume, start it again:
  ```sh
  docker compose stop
  docker run --rm -v flex_flex-data:/data -v "$PWD":/backup alpine tar czf /backup/flex-backup.tgz -C /data .
  docker compose start
  ```
  The volume name is `<project>_flex-data`, where the project is the folder name by default. Check it with `docker volume ls`.
- **Restore:** stop the stack, extract the archive into an empty volume with the same command using `tar xzf`, start again.
- Each user can also download a ZIP of their photos and a CSV of their entries from **Settings → Your data**.

## Limits

- Alignment corrects scale, rotation and position, not perspective: a different camera distance or height changes the proportions and cannot be fully undone.
- Face blur on exports and share links is not a guarantee of anonymity: body features, tattoos and the background can still identify someone. A photo where no person was detected cannot be blurred, so it cannot be exported with blur.

## Development

See `CLAUDE.md` for the commands, and `docs/SPEC.md` for the full product and technical spec.

```sh
# Backend
cd backend
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
python scripts/fetch_models.py   # pose models, about 300 MB
pytest
DATA_DIR=./data alembic upgrade head && DATA_DIR=./data uvicorn app.main:app --reload

# Frontend (in another terminal)
cd frontend
npm ci
npm run dev
```

### Alignment lab

To check or tune the alignment on your own photos, put one folder per slot in `testdata/private/` (ignored by git, see `testdata/README.md`) and run:

```sh
cd backend
python -m app.align_check ../testdata/private/front --reference medoid --out ../lab_output/front
python -m app.align_check ../testdata/private/front --self-test 3
```

The first command writes overlays, residuals, a contact sheet and flipbooks (aligned and raw) to `lab_output/`, which is ignored by git. The second measures the algorithm alone on synthetic re-shots of each photo.

## License

MIT, see [LICENSE](LICENSE). The app icon is Lucide's "biceps-flexed" (ISC, see `frontend/public/LICENSE-lucide.txt`).
