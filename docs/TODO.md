# TODO

What is next, most useful first. What is done is described in the README, `docs/SPEC.md` and `CHANGELOG.md`.

## Before 1.0

1. **Try the Android app on a real phone.** It builds and its logic is reviewed, but no session has been shot with it yet. Check:
   - sign-in, and that the session renews (no sign-in again after a month of use);
   - the camera, ghost and level;
   - the four shots and the upload;
   - the gallery copy;
   - the Health Connect import;
   - the reminders;
   - backup to Google Drive and restore.
2. **Android distribution.** Releases are signed with the release key (set up 2026-10-13). Next: an "Install the Android app" section in the README (Obtainium tracking the GitHub releases), and a version check against the server so the app can say when an update is out. Google's developer verification (global in 2027) may add an "advanced flow" step for installs outside the Play Store; revisit then (F-Droid is the free alternative to the Play Store).
3. **Try the email setup on a real mail provider**: reset link and reminder delivered, not in spam (SPF and DKIM of the sender domain are the operator's).
4. **Make the repository public**: last look at the history and the README, enable private vulnerability reporting (`SECURITY.md`), check the first release workflow run (images on GitHub Container Registry set to public, APK attached).
5. **Android: framing hints right after an upload.** Poll the timeline until detection has run, then show the hints of each new photo.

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
