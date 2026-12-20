# Android app

A native Android client of the Flex API, in `mobile/`. The web app stays desktop first; the phone gets the things a browser does badly: a camera with a ghost of the reference, a level, local reminders, and weight from Health Connect.

How to build and install it: [`mobile/README.md`](../mobile/README.md).

## Stack

- Kotlin, Jetpack Compose, Material 3.
- Retrofit 3, Moshi, OkHttp 5.
- CameraX, WorkManager, Health Connect.
- MVVM-style screens with manual dependency injection: one `AppContainer`, built in `FlexApp`.
- No local database: it is a thin client of the server.
- minSdk 28 (Android 9), targetSdk 35.

The repo is public, so:
- release signing secrets live in a git-ignored `mobile/keystore.properties`, never in `build.gradle.kts`;
- no server address is in the code: the user types it at first launch.

## Network

The app talks to the user's own server, normally through Tailscale.

- `https://` addresses and Tailscale addresses (`100.64.0.0/10`, `*.ts.net`) are encrypted on any network.
- A home address over plain HTTP (`http://192.168.x.x:port`, `10.x`, `172.16-31.x`) works at home, and away through Tailscale subnet routes.
  - The app accepts it in the foreground.
  - Background work (Health Connect sync, reminders) runs only while a VPN is active, so the token is never sent in clear on someone else's network that happens to use the same address range.
- Any other plain HTTP address shows a warning: photos would travel unencrypted.

Cleartext is allowed by the manifest so that home addresses work. The app's checks above decide when it is used.

## Authentication

- `POST /api/auth/login` with `{"username", "password", "return_token": true}` returns the JWT, sent as `Authorization: Bearer` afterwards.
- The token is encrypted with an AES key that never leaves the Android Keystore. App data is excluded from cloud backups and device transfers (`res/xml/data_extraction_rules.xml`), so it is set again on a new phone. The password is never stored.
- Sessions slide: when the server sends a fresh token (`X-Flex-Token`, once the current one has used half its lifetime), the app stores it. Background syncs keep it fresh, so a phone in use never has to sign in again.
- A 401 (token unused for `SESSION_DAYS`, password changed, "sign out everywhere", account deleted) clears the token and returns to the sign-in screen.
- "Forgot your password?" on the sign-in screen asks the server for a reset link by email when it can send one, else says to ask the administrator.

## Screens

**Sign in**
- The server address and the account.
- Warns about plain HTTP outside a home or Tailscale address.

**Timeline**
- One slot at a time, chosen in the slot switcher.
- Each photo is drawn with the alignment matrix and display frame from `/api/timeline`, exactly as on the web.
- On the photo: a tap on the left third goes to the previous session, on the right third to the next (stories style, with a tick of haptics). Pinch zooms (up to 5x), one finger pans while zoomed, a double tap in the middle zooms in there or back out. The zoom is a view transform over the aligned rendering, kept per slot while moving through time, so one muscle can be followed across the series; the photo never leaves its frame.
- A slider over the dates, and "Overlay previous session" (ghost).
- **Colours** (even colours): the timeline's `colour_gain` applied as a colour matrix when drawing, display only; remembered on the phone, also in full screen and in Compare.
- The weight tiles end with one pill split in two: edit on top, delete under it. The delete dialog asks what to delete: the photo on screen (the default; the session keeps its other photos and measurements) or the whole session. A session with one photo only offers the whole session. After a photo is deleted, the timeline shows the session before it.
- The framing hints of the photo as a small warning chip over its bottom left corner (also in full screen), never in the layout, so the photo keeps its size from one session to the next. A tap shows the sentence; it closes after 4 s, on a second tap, or with the next session.
- The session's metrics as tiles (weight, body fat, each tape measurement it has), each with its change since the previous session that recorded it, and an edit dialog for all of them. Values are in the user's units: kg and cm, or lb and in. Only the fields that changed are sent.
- Avatar menu: Settings, Sign out, and "Update to x.y.z" when the server is newer than the app (with a dot on the avatar). The app and the server share one version number, so the app only asks its own server (`/api/health`); the releases page opens in the browser, on a tap.
- **Framing check after an upload** (`data/FramingCheck.kt`): a pill over the photo while the server works. The app polls `GET /api/entries/{id}` every 2 s until no uploaded photo is `pending`, for 5 minutes at most, then reads the hints from the timelines.
  - Something to fix: a sheet lists the hints per slot (also "no body found" and "hard to align"). **Retake** opens the camera on those slots only.
  - Nothing to fix: "Framing looks good" for 4 s. On a first session there is no reference to compare with, so it says nothing.
  - The timeline then reloads with the new alignment, staying on the photo on screen.

**Share (before and after)**
- From the timeline's Share action: a card rendered by the server, Story 9:16 or Post 4:5. Still: one image with both photos (`/api/export/social.png`). Animated: an MP4 going through every session between the two (`POST /api/export/timelapse` with `card`, polled until done, then downloaded); the preview loops it muted and shows the render progress. Every change starts a new job after a short pause; results of older jobs are ignored.
- Before and after sessions of one slot (defaults: the first session and the one on screen), and the look switches: blur face (with a note that it is not anonymity), blur background, even colours. The card preview follows every choice.
- Share hands the PNG to the Android share sheet (Instagram, messages, …) through a FileProvider limited to `cache/shared/`, which holds only the last card. Save writes it to `Pictures/Flex/` (the video to `Movies/Flex/`). Rendered videos wait in `cache/video/` only while the screen is open.

**New session (camera)**
- The slot's reference photo as a ghost, with adjustable opacity. Without a reference yet, a generic silhouette with head and feet lines.
- A level from the gravity sensor: green when the phone is upright and straight. It warns but never blocks the shutter.
- Timer: none, 3 or 10 s. Back or front camera.
- Front, Back, Side and Extra in a row, then one upload dated today.
- Each shot is also copied to `Pictures/Flex/<date>/` before the upload, unless turned off in Settings. A failed upload loses nothing.
- A retake (from the framing check) shows only the slots to take again and replaces their photos in the same session (`PUT /api/entries/{id}/photos/{slot}`).
- A retry after a failure puts the photos into the session if the first attempt reached the server, instead of creating a second one.

**Import from gallery** (`ui/capture/ImportScreen.kt`)
- For photos taken with another camera app. Opened from the avatar menu, the gallery button left of the shutter (before any shot), or the camera permission screen.
- Four tiles, Front, Back, Side and Extra: each opens the system photo picker (no storage permission). The user sorts the photos; the app never guesses the slot.
- The session date is the EXIF date of the first photo picked, else today, and a date picker changes it (no future date). A photo with another EXIF date is pointed out.
- The files are copied to the cache, then sent as they are (JPEG, HEIC, PNG, WebP): the server reads the format, the orientation and strips the metadata.
- A date that already has a session: the photos go into its free slots (`PUT /api/entries/{id}/photos/{slot}`), like the web import. A slot already filled there is refused with a message, never replaced.
- Then the same framing check as the camera; for imported photos its button reads "Choose another photo" and opens this screen on those slots, replacing them in the same session.

**Compare**
- Before and after of one slot, with a wipe line to drag (or tap), and the days and weight between them.

**Settings**
- Server and version, account, app version, and which of the two to update when they differ.
- Health Connect import.
- The gallery copy switch, with a note about cloud photo backups.
- **Backup:** "Save a backup…" downloads the backup ZIP (every photo and all the data) into a file picked with the system picker: the phone, or a cloud drive such as Google Drive, without Flex talking to it. "Restore…" sends such a ZIP back to the server and follows the restore.
- Delete the account, confirmed with the password.
- Appearance: System, Light or Dark, applied at once (system bar icons included).

## Background work

**Reminders** (`ReminderWorker`)
- Checks `/api/reminders/status` every few hours.
- Posts one local notification a day when a session is due, not before the hour the user usually shoots at (`usual_hour`).
- No push server.

**Health Connect** (`HealthSync`, `HealthSyncWorker`)
- Reads weight and body fat, with permission, and fills the sessions that have none: the reading of the same day, else the closest within 2 days.
- Values typed in Flex are never overwritten. Readings the server would refuse are skipped.
- It runs every time the app opens, and twice a day in the background when the background-read permission is granted.
- It also asks for history access: without it, Health Connect only shares the last 30 days.

## Next

- An offline queue for uploads made without network.
- A home-screen widget (last photo, days since).
- "Share to Flex" from the gallery (the share sheet, on top of Import from gallery).
