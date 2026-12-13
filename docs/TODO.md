# TODO

What is next, most useful first. What is done is described in the README, `docs/SPEC.md` and `CHANGELOG.md`.

## Before 1.0

1. **Android distribution.** Releases are signed with the release key (set up 2026-10-13). The README explains the install (the APK of each GitHub release, Obtainium for updates). Next: a version check against the server so the app can say when an update is out. Google's developer verification (global in 2027) may add an "advanced flow" step for installs outside the Play Store; revisit then (F-Droid is the free alternative to the Play Store).
2. **Try the email setup on a real mail provider**: reset link and reminder delivered, not in spam (SPF and DKIM of the sender domain are the operator's).
3. **Make the Docker images public.** The repository is public since 2026-12-13, but the two packages on GitHub Container Registry (`flex-backend`, `flex-frontend`) still refuse anonymous pulls: set their visibility to public in the package settings, then check `docker compose pull` without a login.
4. **Android: framing hints right after an upload.** Poll the timeline until detection has run, then show the hints of each new photo.

## Later

- An offline upload queue in the Android app.
- A home-screen widget: last photo, days since.
- Expose share links outside the home network, for example with a tunnel. They are off by default (`SHARE_LINKS_ENABLED`).
- Real-world measurements from the optional height: only if a reliable calibration exists.
- Scene registration as a cross-check of the alignment (see the SPEC roadmap).
- Translations: every UI string is already in `frontend/src/strings.ts`.

## Decided against

- **Body measurements estimated from the pose and the height.** Joint centres give skeletal distances, which don't change with muscle or fat: a curve would be flat and misleading. The tape measurements replace it.
- **Automatic slot guessing at import.** The user sorts every photo.
- **Perspective correction.** It would distort the body; the framing check tells the user what to change instead.
- **A phone layout or PWA for the web app.** The Android app covers the phone.
- **Google Drive inside Flex** (OAuth, API keys). Backups reach Google Drive through Android's file picker, and whole-server copies through rclone, so Flex never talks to a third party.
