# Flex

Self-hosted, multi-user web app to track body changes with photos.

Each entry holds up to four photos (front, back, side and one bonus pose), a weight and a date. Photos are aligned automatically on the skeleton (head, shoulders, hips, knees, feet), so scrubbing through the timeline shows only the body changing, not the camera.

> **Status: early development.** Accounts, photo upload and automatic alignment work on the server side. The web interface (timeline viewer) is being built. Do not rely on it for real data yet.

## Principles

- **Your photos stay on your server.** No third-party calls, no analytics, no external fonts or CDNs. Photos are only served to their owner, after an ownership check.
- **Alignment on rigid anchors, never on the silhouette.** The body is supposed to change; an algorithm that maximises silhouette overlap would hide exactly what you want to see.
- **Open models only.** Pose detection uses Apache 2.0 models (RTMPose and YOLOX from OpenMMLab) run locally on the CPU. They are downloaded and checksum-verified when the Docker image is built, so the backend image is about 1.2 GB. Detection takes about 2 seconds per photo and runs in the background after an upload.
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

Already have progress photos? Use **Import** to upload a ZIP of them: you will see each photo and choose Front, Back, Side or Extra, and photos taken the same day become one entry.

## Configuration

All settings are environment variables, read from `.env` next to `docker-compose.yml`.

| Variable | Default | Description |
|---|---|---|
| `FLEX_BIND` | `127.0.0.1` | Interface the web app listens on. Keep the default behind a reverse proxy. |
| `FLEX_PORT` | `8080` | Port the web app listens on. |
| `SECRET_KEY` | generated | Signs session tokens. If empty, a random key is created once and kept in the data volume. |
| `COOKIE_SECURE` | `false` | Set to `true` when served over HTTPS. |
| `SESSION_DAYS` | `30` | Session lifetime. |
| `ALLOW_REGISTRATION` | `true` | Default for "registration open". The first account can always register. Once the admin changes it in the app, the app setting wins. |
| `MAX_UPLOAD_MB` | `25` | Maximum size of one uploaded photo. |
| `MAX_IMPORT_MB` | `2048` | Maximum size of a ZIP archive imported at once. |
| `MAX_IMPORT_FILES` | `1000` | Maximum number of photos in one ZIP archive. |
| `SHARE_LINKS_ENABLED` | `false` | Allow read-only public share links with an expiry. |
| `PUBLIC_URL` | | Public URL of the app, needed for single sign-on redirects. |
| `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` | | Optional OpenID Connect login. Enabled only when all three are set. Redirect URI: `<PUBLIC_URL>/api/auth/oidc/callback`. |
| `OIDC_SCOPES` | `openid profile` | Scopes requested from the OIDC provider. |

## Deployment and security

- Put Flex behind a reverse proxy that terminates HTTPS (Caddy, Traefik, nginx), then set `COOKIE_SECURE=true`. Body photos are sensitive: do not expose the app over plain HTTP.
- The backend is not published; only the frontend container listens, on `127.0.0.1` by default.
- Login rate limiting is minimal (per process, in memory). Add rate limiting or fail2ban at the reverse proxy if the app is reachable from the internet.
- Containers run as non-root users.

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

All data (database and photos) lives in the `flex-data` Docker volume. There is no built-in backup job.

- **Consistent copy:** stop the stack (`docker compose stop`), copy the volume, start it again:
  ```sh
  docker compose stop
  docker run --rm -v flex_flex-data:/data -v "$PWD":/backup alpine tar czf /backup/flex-backup.tgz -C /data .
  docker compose start
  ```
  The volume name is `<project>_flex-data`, where the project is the folder name by default. Check it with `docker volume ls`.
- **Restore:** stop the stack, extract the archive into an empty volume with the same command using `tar xzf`, start again.
- Each user can also download a ZIP of their own photos and a CSV of their entries from the settings (coming soon).

## Limits

- Alignment corrects scale, rotation and position, not perspective: a different camera distance or height changes the proportions and cannot be fully undone.
- Face blur on exports and share links (coming soon) is not a guarantee of anonymity: body features, tattoos and the background can still identify someone.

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

MIT, see [LICENSE](LICENSE).
