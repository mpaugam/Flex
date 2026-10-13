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
- One slot at a time: tabs, or swipe.
- Each photo is drawn with the alignment matrix and display frame from `/api/timeline`, exactly as on the web.
- A slider over the dates, and "Overlay previous session" (ghost).
- The framing hints of the photo.
- The session's weight, body fat and waist, with an edit dialog (all tape measurements). Values are in the user's units: kg and cm, or lb and in. Only the fields that changed are sent.
- Avatar menu: Settings, Sign out.

**New session (camera)**
- The slot's reference photo as a ghost, with adjustable opacity. Without a reference yet, a generic silhouette with head and feet lines.
- A level from the gravity sensor: green when the phone is upright and straight. It warns but never blocks the shutter.
- Timer: none, 3 or 10 s. Back or front camera.
- Front, Back, Side and Extra in a row, then one upload dated today.
- Each shot is also copied to `Pictures/Flex/<date>/` before the upload, unless turned off in Settings. A failed upload loses nothing.
- A retry after a failure puts the photos into the session if the first attempt reached the server, instead of creating a second one.

**Compare**
- Before and after of one slot, with a wipe line to drag.

**Settings**
- Server and version, account, app version.
- Health Connect import.
- The gallery copy switch, with a note about cloud photo backups.
- **Backup:** "Save a backup…" downloads the backup ZIP (every photo and all the data) into a file picked with the system picker: the phone, or a cloud drive such as Google Drive, without Flex talking to it. "Restore…" sends such a ZIP back to the server and follows the restore.
- Delete the account, confirmed with the password.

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

- Release signing: the release workflow signs the APK when the signing secrets exist (see `mobile/README.md`); until then releases carry a debug build. Possibly an update check against the server.
- Framing hints right after an upload, once detection has run.
- An offline queue for uploads made without network.
- A home-screen widget (last photo, days since).
- "Share to Flex" from the gallery.
