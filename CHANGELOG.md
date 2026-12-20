# Changelog

Every release of Flex: the server (web app and API, one Docker image each) and the Android app share one version number. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). Until 1.0, a minor version may change the API or need a migration (run automatically at start).

To upgrade, pull the new images and restart: `docker compose pull && docker compose up -d`. A backup first never hurts (**Settings → Your data → Download**).

## [Unreleased]

## [0.10.1] - 2026-12-20

### Fixed
- Export captions and footers write every month the same short way ("15 May 2026 – 20 Dec 2026"), instead of mixing "May" with "December".

## [0.10.0] - 2026-12-20

### Added
- **Personal access tokens** (Settings → Access tokens) for your own scripts and assistants, sent as `Authorization: Bearer`. Shown once, stored hashed, optional expiry. Scopes: **read** (entries, timelines, photos, PNG exports, trends) and **measurements:write** (an entry's numbers, and new entries without photos). A token can never upload or delete photos, touch alignment, the account, share links or admin.
- **More measurements**: neck, shoulders, hips, abdomen, and left and right arm, forearm, thigh and calf, in cm; skinfolds (abdominal, suprailiac, thigh) in mm; and the **conditions** of the measurement (morning fasted, after a workout, other), with a filter in the trends. The forms show only the measurements you use, plus "Add a measurement". Existing arm and thigh values stay as "side not set". CSV, backup and restore carry the new fields.
- `GET /api/export/grid.png`: several views of several sessions in one image, a row per view and a column per session, with date, weight, waist and conditions, sized to stay small. `sheet.png` also takes dates.
- `GET /api/entries?from=&to=` and `GET /api/trends.json` (raw numbers with the change since the previous and the first entry, in kg, cm, mm and %).
- Delete one photo without deleting its session. Android: the delete button under the weight tiles now asks whether to delete the photo on screen or the whole session. Web: a **Delete** action next to Replace and Adjust on each photo. The slot is realigned without it.

### Fixed
- Android: after a deletion, the timeline could show "Cannot load: The coroutine scope left the composition" while it was only reloading.

## [0.9.9] - 2026-12-20

### Added
- Android: **Import from gallery** (avatar menu, or the gallery button in the camera screen) makes a session from photos already on the phone. You pick the photo of each view with the system photo picker, which needs no storage permission. The date comes from the first photo, and you can change it. On a date that already has a session, the photos fill its empty views; a view that already has a photo is refused rather than replaced. The framing check offers to choose other photos instead of a retake.

## [0.9.8] - 2026-12-13

### Added
- Android: after an upload, the app waits for the server to detect and align the photos, then lists what to change in each one (distance, tilt, position, no body found). **Retake** opens the camera on those photos only and replaces them in the same session. When nothing is wrong, it says so.
- Android: when the server runs a newer version than the app, a dot on the avatar, an entry in its menu and a line in Settings lead to the releases page. The app compares itself with your server only, never with GitHub.

### Changed
- The Docker images carry the label `flex.rollback`, and `scripts/deploy.ps1 -Stage` keeps the last three versions on the host, so a host's image clean-up can spare them and a rollback stays possible.

### Fixed
- `scripts/deploy.ps1` uses Windows OpenSSH explicitly and checks every exit code: an `ssh` shell script earlier in the PATH made it skip the copy and still report the release as staged. It now also checks the version is on the host before saying so.

## [0.9.7] - 2026-12-13

### Security
- Pillow 13.0.0 (the image decoder every upload goes through: 42 known vulnerabilities fixed since 12.3.0) and Authlib 1.9.1 (single sign-on).

### Fixed
- Restoring a backup keeps the joints of every photo, including the ones corrected by hand. It used to drop them and run the detection again, which lost the corrections.
- A restored manual adjustment stays within the limits the adjust dialog accepts.
- The progress of a timelapse export moves while it renders (it stayed at 0 until the end, except for the animated cards).
- Share links and timelapses show the new date or body fat after a session is edited, instead of a cached image with the old caption.
- A share link whose image is gone shows "expired" instead of a broken image, and an image link no longer renders twice on first view.

### Removed
- The interactive API page (`/api/docs`): it loaded its script from a CDN, against the no-third-party rule (and the Content Security Policy blocked it). The schema stays at `/api/openapi.json`.

### Changed
- Export ZIPs left by a download cut short are deleted when the server starts.

## [0.9.6] - 2026-10-18

### Changed
- The server uses much less memory: 0.8 GB after photo analysis instead of 2.2 GB, with a 1.2 GB peak instead of 2.3 GB (no memory pool in the pose and segmentation models, fewer glibc heaps). Analysis is about 3 % slower.

## [0.9.5] - 2026-10-14

### Added
- Android: **Colours** in the timeline toolbar (and in full screen): even colours in the viewer, like the web app's toggle, remembered on the phone. Compare follows it.

### Changed
- Delete a session from a bin under the pencil (web and Android: one pill split in two), instead of from inside the edit form.

## [0.9.4] - 2026-10-14

### Added
- **Delete a session**, web and Android: in the session's edit form (web: the pencil under the photos; Android: the measurements dialog), after a confirmation. Its photos are deleted from the server and the timelines realign without them.

### Fixed
- Web: the viewer no longer crashes for a moment when the newest session disappears from the list.

## [0.9.3] - 2026-10-14

### Changed
- Android: a framing warning no longer changes the photo's size. It is a small warning chip on the photo (bottom left, also in full screen); a tap shows the sentence, which folds back by itself.
- Android releases are signed with the project's release key. Coming from a debug build, uninstall the app once (your data stays on the server).

## [0.9.2] - 2026-10-13

### Added
- Android: **full-screen photo** from a button on the photo: the aligned photo edge to edge, the date, weight and body fat over it, the time control at the bottom; zoom and tap navigation work there too.
- Android: **theme choice** in Settings (System, Light, Dark), like the web app.
- Android: **Still or Animated** on the share screen: the animated card renders on the server with its progress shown, plays in a loop, then shares or saves to Movies/Flex.
- **Animated Instagram cards**: the timelapse can render as a story or post card (`card` on `POST /api/export/timelapse`): one big photo going through every session between the two dates, with its date, numbers and a progress bar, lingering on the first and last. MP4 for Instagram.

### Changed
- Instagram cards end with the Flex logo at the bottom right instead of a tagline.
- **Web redesign in the Android app's style**: tonal surfaces, metric tiles with neutral change pills, pill selectors, rounded cards, a blue avatar and the day line above the date. Changes are no longer coloured green or red.
- Web focus mode: photos centred between the title and the trend, which sits at the very bottom.

## [0.9.1] - 2026-10-13

### Added
- **Instagram cards**: a before/after card sized for a story (9:16) or a post (4:5), dark, with the change in big type, both aligned photos and the weight, body fat and waist changes. In the web export menu (`GET /api/export/social.png`).

### Changed
- **Android redesign**: metric tiles with changes at the top of the timeline, a pill slot switcher, a time control with the first and last dates, an action bar (Overlay, Compare, Share, camera); a camera screen like a camera app; restyled compare, settings, sign-in and measurements; Flex's blue everywhere, light and dark.
- **Android: pinch to zoom** on the timeline photo, kept while stepping through time; **tap the left or right third** for the previous or next session (the horizontal swipe no longer switches slots: use the slot switcher); double-tap to zoom in or out.
- **Android: Instagram cards**: pick the sessions, story or post and the look, preview, then share (Instagram is in the share sheet) or save to the gallery.
- Android: Compare shows the weight change in the user's unit.

## [0.9.0] - 2026-10-13

### Added
- **Backup and restore.** The data export is now a full backup: every photo, the entries, and the joints, references and manual adjustments of every photo (`flex-backup.json`). **Settings → Restore a backup** rebuilds an account from it, on the same server or another one, without running the pose model again. Restoring merges: existing entries and photos are kept, only what is missing is added, and restoring twice changes nothing.
- **Android: save a backup anywhere** with the system file picker, Google Drive and other cloud drives included, and restore one.
- **Forgotten password.** With email set up (`SMTP_*` settings), "Forgot your password?" sends a reset link that works once, for an hour. Without email, the admin creates the same link from the admin page and hands it over.
- **Email** in Settings (optional), used only for reset links and reminders.
- **Photo reminders by email**, one per due period, in the morning.
- **Calendar**: the photo reminder as a recurring event, added to Google Calendar in one click, or as an `.ics` file for any calendar app.
- **Delete your own account**, confirmed with your password (web and Android). When the admin leaves, the oldest account becomes admin.
- **Play** on the home screen (or Space): goes through every session, oldest first, at three speeds.
- **Focus mode** shows the trend chart across the whole width under the photos.
- Android: "Forgot your password?" on the sign-in screen.
- Published Docker images on GitHub Container Registry (amd64 and arm64): `docker compose up -d` no longer needs a build. `FLEX_VERSION` pins a release.
- Releases on GitHub with these notes and the Android APK.
- A synthetic mannequin photo series (`scripts/demo`), for demos, screenshots and tests. README screenshots.
- `SECURITY.md`, `CONTRIBUTING.md`, this changelog.
- Tests: frontend unit tests (vitest), end-to-end tests of the main flows in a real browser (Playwright), and the Android build and lint, all in CI. The Docker job now starts the stack and checks it answers.

### Changed
- **Sessions renew themselves while in use** (web and Android): a phone or browser you use never has to sign in again. One left unused for `SESSION_DAYS` (30 days by default) does.
- Content Security Policy: `media-src` and `object-src` set; `Cross-Origin-Opener-Policy: same-origin`.
- The server logs a warning when `SECRET_KEY` is shorter than 32 characters.

### Fixed
- Arrow keys now move through sessions even right after clicking a toolbar button.
- Migrations run with foreign keys off and check them afterwards. On SQLite, a migration that rebuilds a table (batch mode) would otherwise cascade-delete the rows that point to it.

### Migration
- Adds `email`, `email_reminders` and `reminder_emailed_on` to users. Automatic at start.

## [0.8.6] - 2026-10-13

### Added
- Long contact sheets: up to 120 photos, as a grid or with a chosen number of photos per row; also for share links.
- Focus mode on the home screen: full screen, photos only, with the date, weight and body fat.

### Changed
- Exports redesigned like the app: Inter typeface, rounded photos, captions with date, weight, body fat and a change pill, a footer with the range and the wordmark. Uncovered corners take a neutral tone from the photo itself.
- Year in review with stat tiles and a weight chart.
- Smaller date and a quieter alignment badge on the home screen.

### Fixed
- No light halo around the body with background blur in exports and videos.

## [0.8.5] - 2026-10-13

### Changed
- Documentation rewritten and checked against the code.

### Fixed
- Android: the session token is encrypted with the Keystore and excluded from backups and transfers; background work only runs over an encrypted path; Health Connect skips invalid readings; a retried upload never creates a second session.
- A person mask written for a photo deleted meanwhile is removed. Public contact sheets are cached.
- `.gitignore` no longer hides the Android `data` package.

## [0.8.4] - 2026-10-13

### Added
- **Background blur** in the viewer and in exports (U²-Net human segmentation, run locally).
- Exports and share links use the viewer's look: face blur, background blur, even colours.
- Android: each shot is also saved to `Pictures/Flex/<date>/` before the upload.

### Changed
- Photos-first home screen: the numbers and trends sit under the photos.
- Even colours match all slots of a session, from the wall behind you.

## [0.8.3] - 2026-10-13

### Added
- **Even colours**: white balance and exposure matched across photos, from the background.
- Active phase shown beside the date.

### Migration
- Adds the photo colour statistics.

## [0.8.2] - 2026-10-13

### Changed
- Redesign as a 2026 health app: metric tiles, trends always visible, framing notes under the photos.
- Android: avatar menu, square camera button, top bars with a back arrow, generic silhouette for a first session.

## [0.8.1] - 2026-10-13

### Added
- Android app, first version: timeline, camera with a ghost of the reference and a level, compare, weight and measurements, reminders, Health Connect import.

### Changed
- Design pass on the web app.

## [0.8.0] - 2026-10-12

### Added
- Tape measurements (waist, chest, arm, thigh) and training phases (bulk, cut, maintain, recovery).
- Framing hints: farther or closer, tilted, off-centre, head or feet at the edge.
- Ghost of the previous photo, difference view in Compare, year in review.
- Daily database snapshots (`BACKUP_KEEP`), listed on the admin page.
- Import: dates read from file names when photos have no EXIF date.

### Migration
- Adds the measurements and the phase to entries.

## [0.7.1] - 2026-10-12

### Fixed
- The backend did not start from a Windows checkout (CRLF line ends in its entrypoint).

## [0.7.0] - 2026-10-12

### Added
- Contact sheets; timelapses with a chosen time per photo and the wordmark.

### Changed
- Even margins on exported sheets.

## [0.6.0] - 2026-10-12

### Added
- "Compare this" from the home screen; hide or show the Extra photos.

### Fixed
- Security fixes from the first audit.

## [0.5.0] and earlier - 2026-10-12

The first versions: accounts and single sign-on, uploads, pose detection and skeleton alignment, the alignment lab, viewer and timeline, adjust dialog and review queue, compare, exports (before/after, timelapse, face blur), share links, ZIP import with manual sorting, reminders, and deployment scripts.

[Unreleased]: https://github.com/mpaugam/Flex/compare/v0.10.1...HEAD
[0.10.1]: https://github.com/mpaugam/Flex/compare/v0.10.0...v0.10.1
[0.10.0]: https://github.com/mpaugam/Flex/compare/v0.9.9...v0.10.0
[0.9.9]: https://github.com/mpaugam/Flex/compare/v0.9.8...v0.9.9
[0.9.8]: https://github.com/mpaugam/Flex/compare/v0.9.7...v0.9.8
[0.9.7]: https://github.com/mpaugam/Flex/compare/v0.9.6...v0.9.7
[0.9.6]: https://github.com/mpaugam/Flex/compare/v0.9.5...v0.9.6
[0.9.5]: https://github.com/mpaugam/Flex/compare/v0.9.4...v0.9.5
[0.9.4]: https://github.com/mpaugam/Flex/compare/v0.9.3...v0.9.4
[0.9.3]: https://github.com/mpaugam/Flex/compare/v0.9.2...v0.9.3
[0.9.2]: https://github.com/mpaugam/Flex/compare/v0.9.1...v0.9.2
[0.9.1]: https://github.com/mpaugam/Flex/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/mpaugam/Flex/compare/v0.8.6...v0.9.0
[0.8.6]: https://github.com/mpaugam/Flex/compare/v0.8.5...v0.8.6
[0.8.5]: https://github.com/mpaugam/Flex/compare/v0.8.4...v0.8.5
[0.8.4]: https://github.com/mpaugam/Flex/compare/v0.8.3...v0.8.4
[0.8.3]: https://github.com/mpaugam/Flex/compare/v0.8.2...v0.8.3
[0.8.2]: https://github.com/mpaugam/Flex/compare/v0.8.1...v0.8.2
[0.8.1]: https://github.com/mpaugam/Flex/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/mpaugam/Flex/compare/v0.7.1...v0.8.0
[0.7.1]: https://github.com/mpaugam/Flex/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/mpaugam/Flex/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/mpaugam/Flex/releases/tag/v0.6.0
