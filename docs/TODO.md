# TODO

What is next, most useful first. What is done is described in the README, `docs/SPEC.md` and `CHANGELOG.md`.

## Before 1.0

1. **Android distribution.** Google's developer verification (global in 2027) may add an "advanced flow" step for installs outside the Play Store; revisit then (F-Droid is the free alternative to the Play Store).

## Next

- **Import of a smart tape's CSV export** (left and right circumferences): a dry run per date, then commit, matching an entry by date or creating one without photos. Waiting for a real export to build the parser from (`testdata/private/`, git ignored); only a synthetic fixture gets committed. No call to the vendor's servers.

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
