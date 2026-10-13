# TODO

What is next, most useful first. What is done is described in the README and in `docs/SPEC.md`.

## Now

1. **Try the Android app on a real phone.** It builds and its logic is reviewed, but no session has been shot with it yet. Check:
   - sign-in;
   - the camera, ghost and level;
   - the four shots and the upload;
   - the gallery copy;
   - the Health Connect import;
   - the reminders.
2. **Android release:** a signing key (in `mobile/keystore.properties`, git ignored), `assembleRelease`, and a version number shown in Settings. Possibly an update check against the server.
3. **Android: framing hints right after an upload.** Poll the timeline until detection has run, then show the hints of each new photo.

## Later

- An offline upload queue in the Android app.
- A home-screen widget: last photo, days since.
- Expose share links outside the home network, for example with a tunnel. They are off by default (`SHARE_LINKS_ENABLED`).
- Real-world measurements from the optional height: only if a reliable calibration exists.
- Scene registration as a cross-check of the alignment (see the SPEC roadmap).

## Decided against

- **Body measurements estimated from the pose and the height.** Joint centres give skeletal distances, which don't change with muscle or fat: a curve would be flat and misleading. The tape measurements replace it.
- **Automatic slot guessing at import.** The user sorts every photo.
- **Perspective correction.** It would distort the body; the framing check tells the user what to change instead.
- **A phone layout or PWA for the web app.** The Android app covers the phone.
