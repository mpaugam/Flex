# Flex

Self-hosted, multi-user app to track body changes with photos.

Each session holds up to four photos (front, back, side and one extra pose), with an optional weight, body fat, tape measurements and training phase. Photos are aligned automatically on the skeleton, so scrolling through the timeline shows only the body changing, not the camera.

There are two clients: a web app (desktop first) and a native Android app (`mobile/`) that reaches your server over Tailscale.

> **Status: alpha.** Used daily on real photo histories by a couple of people. Expect rough edges, especially in the Android app, and keep a backup (Settings → Your data). What changed in each version: [CHANGELOG.md](CHANGELOG.md).

![The home screen: a session's front, back and side photos, aligned, with weight, body fat and the trend](docs/images/home.png)

<sub>Screenshots show a synthetic mannequin (`scripts/demo`), not a real person.</sub>

## Features

**Viewer**
- The four photos of a session side by side, all the same size, with the body at the same place in every session.
- A timeline on the right, with one marker per session and coloured bands for training phases.
- Under the photos: weight, body fat and tape measurements, their change since the first or the previous session, and a trend chart.
- Toggles:
  - **Ghost**: the previous photo overlaid, faintly.
  - **Even colours**: white balance and exposure matched across all photos, from the wall behind you.
  - **Blur background**: the room blurred, the body sharp.
  - **Guides**: horizontal lines through head, shoulders, hips, knees and feet.
  - **Focus mode**: full screen, photos only, with the date, weight, body fat and the trend across the bottom.
- **Play** (or Space) goes through every session, oldest first.
- Display only: your stored photos are never modified.

| Focus mode | Compare |
|---|---|
| ![Focus mode: the photos, large, and the trend across the bottom](docs/images/focus.png) | ![Compare: a wipe between the first and the last session](docs/images/compare.png) |

**Alignment**
- A quality status per photo (aligned, check, adjusted by hand) and a **review page** for the ones that need a look.
- An **adjust dialog**: move, scale and rotate by hand against a ghost of the reference, or drag a misplaced joint and let the alignment recompute.
- A **framing check** under each photo: farther or closer than the reference, phone tilted, off-centre, head or feet at the edge. It tells you how to shoot the next session better.

**Compare and export**
- **Compare** two sessions with a wipe, a blend or a difference view.
- **Export**:
  - a before/after image;
  - an Instagram story (9:16) or post (4:5) card;
  - a contact sheet of any dates, up to 120, as a grid or a long sheet;
  - a year in review;
  - a timelapse (MP4 or GIF, time per photo of your choice);
  - read-only share links with an expiry.
- Each export can use face blur, background blur and even colours.

| Before/after image | Instagram story |
|---|---|
| <img src="docs/images/before-after.png" alt="A before/after export: the first and last session side by side, with dates, weight, body fat and the change" width="520"> | <img src="docs/images/story.png" alt="An Instagram story card: the weight change in large type, before and after photos, and stat tiles" width="270"> |

**Data**
- **Import a ZIP** of an existing photo history. You sort each photo yourself (Front, Back, Side, Extra), and photos of the same day become one session. Dates come from EXIF, else from the file name.
- **Back up and restore**: one ZIP holds every photo and all your data (joints, references and adjustments included), and restores on this server or another. From the Android app, save it straight to a cloud drive such as Google Drive.
- **Photo reminders**: in the app, by email, or as a recurring event in Google Calendar or any calendar app.
- kg or lb (cm or in), light and dark themes, optional single sign-on (OIDC).
- **Accounts**: sessions that renew while you use them, a forgotten password by email (or a link from the admin), and deleting your own account.
- An admin page: accounts, reset links, registration, database snapshots.

**Android app**
- A camera with your reference photo as a ghost (or a generic silhouette for your first session), a level and a timer.
- The four shots, then one upload.
- Timeline, compare, and weight and measurements.
- Weight and body fat imported from **Health Connect** (smart scales, Google Health).
- Local reminders, backup to a cloud drive.
- Pinch to zoom on a muscle and keep the zoom while stepping through time (tap left or right).
- Instagram story and post cards, shared straight from the app.

| Timeline | Camera with the ghost | Instagram card |
|---|---|---|
| <img src="docs/images/android-timeline.png" alt="Android timeline: metric tiles, the aligned photo, the time control and the action bar" width="216"> | <img src="docs/images/android-capture.png" alt="Android camera: the reference as a ghost, a level line, the timer and the shutter" width="216"> | <img src="docs/images/android-share.png" alt="Android share screen: a preview of the Instagram story card, format, sessions and look" width="216"> |

See [`mobile/README.md`](mobile/README.md).

## Principles

- **Your photos stay on your server.** No analytics, no external fonts or CDNs, no calls to third parties at runtime. The models are downloaded once, when the Docker image is built. Photos are served only to their owner, and uploads are re-encoded without metadata (EXIF, GPS, XMP, colour profiles).
- **Alignment on rigid anchors, never on the silhouette.** The body is supposed to change, so an algorithm that maximises silhouette overlap would hide exactly what you want to see. The person outline is only used to blur the background.
- **No distortion.** Photos are only moved, scaled and rotated, never warped. A different camera height or distance cannot be undone without distorting the body, so Flex tells you instead.
- **Open models, run locally on the CPU**, all Apache 2.0:
  - RTMPose and YOLOX (OpenMMLab) for the pose, about 2 to 5 s per photo;
  - U²-Net "human seg" for the person outline, about 0.5 s per photo.

## Quick start

Requirements: Docker with the compose plugin, and about 2 GB of disk for the images (the backend image is about 1.6 GB, models included). The images are published for amd64 and arm64 (a Raspberry Pi 5 works).

```sh
git clone https://github.com/mpaugam/Flex.git flex
cd flex
cp .env.example .env   # optional, every setting has a default
docker compose up -d
```

Open http://localhost:8080. **The first account you create becomes the administrator.** The admin can close registration afterwards.

- `docker compose up -d --build` builds the images from your checkout instead of pulling them.
- **Upgrading:** `docker compose pull && docker compose up -d`. Migrations run at start. `FLEX_VERSION` in `.env` pins a release; read the [changelog](CHANGELOG.md) first.

Already have progress photos? Use **Add entry → Import a ZIP**.

### The Android app

It is not on the Play Store. Each [GitHub release](https://github.com/mpaugam/Flex/releases) carries a signed APK (`Flex-<version>.apk`): download it on the phone and allow the install. To be told about updates, track the repository in [Obtainium](https://github.com/ImranR98/Obtainium). Use the app version that matches your server: the app tells you when the server is newer. On first start, enter your server's address: an `https://` address, or a home or Tailscale address (see **Deployment and security**). Building it yourself: [`mobile/README.md`](mobile/README.md).

## Configuration

All settings are environment variables, read from `.env` next to `docker-compose.yml`. `.env.example` lists them with comments.

| Variable | Default | Description |
|---|---|---|
| `FLEX_BIND` | `127.0.0.1` | Interface the web app listens on. Keep the default behind a reverse proxy. |
| `FLEX_PORT` | `8080` | Port the web app listens on. |
| `FLEX_TRUSTED_PROXY` | `127.0.0.1/32` | Address or network of your reverse proxy. The client address it forwards is used for rate limiting; anyone else's forwarded address is ignored. |
| `SECRET_KEY` | generated | Signs session tokens. If empty, a random key is created once and kept in the data volume. |
| `COOKIE_SECURE` | `false` | Set to `true` when served over HTTPS. |
| `SESSION_DAYS` | `30` | Session lifetime. Sessions in use renew themselves, so only a device left unused that long signs out. |
| `ALLOW_REGISTRATION` | `true` | Default for "registration open". The first account can always register. Once the admin changes it in the app, the app setting wins. |
| `MAX_UPLOAD_MB` | `25` | Maximum size of one photo. The web server also caps a whole upload at 128 MB, enough for four photos at this limit. |
| `MAX_IMPORT_MB` | `2048` | Maximum size of a ZIP archive. The web server caps imports at 2100 MB, so higher values have no effect without changing `frontend/templates/default.conf.template`. |
| `MAX_IMPORT_FILES` | `1000` | Maximum number of photos in one ZIP archive. |
| `SHARE_LINKS_ENABLED` | `false` | Allow read-only public share links with an expiry. |
| `BACKUP_KEEP` | `7` | Daily database snapshots kept in the data folder (`backups/`). `0` turns them off. |
| `FLEX_THREADS` | CPU quota | Threads used by the models. By default, the container's CPU limit (`cpus:`), else every core. |
| `FLEX_VERSION` | `latest` | Release of the images to run, for example `0.9.0`. |
| `PUBLIC_URL` | | Public URL of the app, for links in emails and single sign-on redirects. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | `587`, `starttls` | Optional email, for password reset links and photo reminders. On when `SMTP_HOST`, `SMTP_FROM` and `PUBLIC_URL` are set. Your own mail server or provider; nothing else is ever sent. |
| `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` | | Optional OpenID Connect login, enabled only when all three are set. Redirect URI: `<PUBLIC_URL>/api/auth/oidc/callback`. |
| `OIDC_SCOPES` | `openid profile` | Scopes requested from the OIDC provider. |

## Deployment and security

- **HTTPS.** Put Flex behind a reverse proxy that terminates HTTPS (Caddy, Traefik, nginx), then set `COOKIE_SECURE=true`. Body photos are sensitive: don't expose the app over plain HTTP.
- **Private access.** For use at home and on your own devices only, a VPN such as Tailscale is simpler and safer than exposing Flex to the internet. The Android app is designed for it.
- **Containers.** Only the frontend container listens, on `127.0.0.1` by default; the backend isn't published. Both run as non-root users. The models are CPU heavy while they run, so a `cpus:` limit on the backend keeps the host responsive.
- **Rate limiting.** Login rate limiting is minimal (per process, in memory) and keyed on the client address. If the app is reachable from the internet, add rate limiting or fail2ban at the reverse proxy.
- **Share links.** They are off by default. When enabled, a link only opens where the app is reachable: a link made on a home network doesn't open from outside.

### Adding Flex to an existing compose stack

`deploy/compose.shared-example.yml` shows the two services to add to an existing `docker-compose.yml`:
- the backend, with a bind-mounted data folder owned by the container user;
- the frontend, with `FLEX_API_HOST` pointing to the backend service.

`scripts/deploy.ps1` builds both images locally, copies them to the host over SSH and loads them. The start, which needs sudo on most hosts, is yours to type. See the comments at the top of the script and `deploy/deploy.local.example.json`.

## Taking good photos

Alignment fixes position, scale and tilt, but it can't fix a change of perspective, so the setup matters more than any algorithm. On a real series, the alignment itself was accurate to a few hundredths of a percent of body height, while a different camera height alone changed the apparent leg length by up to 18%.

1. **Same camera height, level.** This matters most. Lens at about chest to navel height, phone parallel to the floor. Mark the height and reuse it. The Android app's level helps.
2. **Same place, same distance.** Tape marks on the floor for your feet and for the camera.
3. **Stable phone.** A tripod, or the phone leaned on something, with the timer.
4. **Whole body in frame**, with some margin above the head and below the feet.
5. **Same light, same time of day.** The reminder tells you the hour you usually shoot at.
6. **Fitted clothing**, the same kind every time, so the joints are easy to detect.
7. **Same poses.** Arms slightly away from the body, feet on the marks, facing the camera squarely, or exactly sideways for the side photo, always the same way.

## Backup and restore

**Your own data, any time:** **Settings → Your data → Download** gives one ZIP with every photo at full size, a CSV of your sessions, and everything Flex needs to restore them (`flex-backup.json`: joints, references, adjustments). **Restore a backup** in the same place puts it back, on this server or another; existing sessions are kept and only what is missing is added. The Android app saves the same ZIP wherever the file picker reaches, Google Drive included.

**The whole server:** all data (database and photos) lives in `/data` in the backend container: the `flex-data` volume with the default compose file.

- **Snapshots.** Every day Flex writes a consistent snapshot of the database in `/data/backups/` and keeps the last `BACKUP_KEEP`. A plain copy of the data folder, even while the app runs, therefore always holds a good database. Copying that folder somewhere else is up to you.
- **Full copy, app stopped:**
  ```sh
  docker compose stop
  docker run --rm -v flex_flex-data:/data -v "$PWD":/backup alpine tar czf /backup/flex-backup.tgz -C /data .
  docker compose start
  ```
  The volume is named `<project>_flex-data`, where the project is the folder name by default (`docker volume ls`).
- **Restore.** Stop the stack, extract the archive into an empty volume with `tar xzf`, then start again.
- **Off-site copies.** A scheduled copy of the data folder to another disk or a cloud drive keeps you safe from a dead disk. For example with [rclone](https://rclone.org) (Google Drive, S3, and many more), run daily by cron on the host: `rclone sync /path/to/flex-data remote:flex-backup`. Use the snapshot in `backups/` if the copy runs while the app writes.
- **Deleted accounts.** Deleting an account removes its photos at once. Its rows remain in the database snapshots until they rotate out, after `BACKUP_KEEP` days.

## Limits

- **Perspective.** Alignment corrects scale, rotation and position, not perspective: a different camera distance or height changes the proportions.
- **Even colours** assumes the photos are shot in front of the same wall.
- **Background blur** depends on the person outline, which can miss a hand or include an object touching the body.
- **Face blur is not anonymity.** Body features, tattoos and the background can still identify someone. A photo where no person was detected can't be exported with face blur.

## Development

See `CLAUDE.md` for the commands and rules, `docs/SPEC.md` for the full product and technical spec, `docs/MOBILE.md` for the Android app, and `docs/TODO.md` for what is next.

```sh
# Backend
cd backend
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
python scripts/fetch_models.py   # pose and segmentation models, about 480 MB
pytest
DATA_DIR=./data alembic upgrade head && DATA_DIR=./data uvicorn app.main:app --reload

# Frontend (in another terminal)
cd frontend
npm ci
npm run dev
npm test                  # unit tests
npx playwright test       # end-to-end tests, start their own servers

# Demo data: a synthetic mannequin, 12 sessions, into the running server (account demo)
python scripts/demo/mannequin.py demo && python scripts/demo/seed.py demo
```

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Security issues: [SECURITY.md](SECURITY.md).

### Alignment lab

To check or tune the alignment on your own photos, put one folder per slot in `testdata/private/` (ignored by git, see `testdata/README.md`) and run:

```sh
cd backend
python -m app.align_check ../testdata/private/front --reference medoid --out ../lab_output/front
python -m app.align_check ../testdata/private/front --self-test 3
```

- The first command writes overlays, residuals, a contact sheet and flipbooks (aligned and raw) to `lab_output/`, which is ignored by git.
- The second measures the algorithm alone, on synthetic re-shots of each photo.

## License

MIT, see [LICENSE](LICENSE).
- The app icon is Lucide's "biceps-flexed" (ISC, see `frontend/public/LICENSE-lucide.txt`).
- The wordmark on exports uses Inter (SIL Open Font License).
