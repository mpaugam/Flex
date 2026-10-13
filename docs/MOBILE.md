# Mobile app plan (first pass)

A real native Android app, a thin client of the existing API, reached over Tailscale. The web app stays desktop first.

## Stack

Same as the maintainer's other apps:
- Kotlin, Jetpack Compose, Material 3.
- Retrofit 3, Moshi, OkHttp 5.
- MVVM with manual dependency injection (an `AppContainer`), no local database (thin client).
- WorkManager for reminders. minSdk 28, targetSdk 35.
- CameraX for capture.

It lives in `mobile/` in this repo. Public repo rules apply:
- Signing secrets go in a git-ignored `mobile/keystore.properties`, never in `build.gradle.kts`.
- No server address in the code. The user types it on first launch.

## Network: Tailscale

- The phone and the server are on the same tailnet. On the server, `tailscale serve --bg --https=443 http://127.0.0.1:<flex port>` publishes Flex at `https://<host>.<tailnet>.ts.net` with a valid certificate. Only tailnet devices can reach it; nothing is exposed to the internet.
- HTTPS everywhere, so no cleartext exception. Set `COOKIE_SECURE=true` when Flex is used only through that URL.
- The app's settings screen holds the server URL, with a "Test connection" button that calls `/api/health` and checks the version.

## Auth

- `POST /api/auth/login` with `{"token": true}` returns the JWT. It is kept in EncryptedSharedPreferences and sent as `Authorization: Bearer`. The API already accepts it.
- 401 sends the user back to the login screen. "Sign out everywhere" (token_version) also logs the phone out.

## First-pass screens

1. **Login + server URL.**
2. **Timeline:**
   - one slot at a time, with Front, Back, Side and Extra tabs and a swipe to change slot;
   - a vertical scrubber on the right, same markers and phase bands as on the web;
   - photos drawn with the API matrix (Compose `graphicsLayer` / `Matrix` on the display variant), so they are aligned exactly as on the web.
3. **Capture (the reason for a native app):**
   - CameraX preview with the slot's reference photo as a ghost overlay (adjustable opacity), reusing the timeline matrix and frame;
   - a level indicator from the rotation vector sensor; the shutter is enabled only when the phone is level within about 2°;
   - self-timer (3 or 10 s), front or back camera;
   - shoot front, back, side and extra in a row, then one upload: `POST /api/entries` multipart, with the date from the capture;
   - after upload, poll the timeline and show the framing hints (`items[].framing`) for each photo.
4. **Add weight and measurements** of the current session (`PATCH /api/entries/{id}`).
5. **Compare** two dates with a wipe.
6. **Settings:** server, units (from `/api/auth/me`), reminder interval, sign out.

## Reminders

WorkManager, daily: call `/api/reminders/status`. When `due`, send a local notification "Time for a new photo session", using `usual_hour` to fire around the usual time. No push server needed.

## Later

- Offline queue for uploads made without network.
- A home-screen widget showing the last photo and the days since.
- Share sheet ("share to Flex" from the gallery).

## API needs (already there unless noted)

- Login with `token: true`, Bearer auth, `/api/auth/me`.
- `/api/timeline/slots` and `/api/timeline` (matrix, frame, framing hints).
- `POST /api/entries`, `PUT /api/entries/{id}/photos/{slot}`, `PATCH /api/entries/{id}`.
- `/api/photos/{id}/img`.
- `/api/reminders/status`.
- To add: a small `GET /api/version` compatibility check (or reuse `/api/health`).
