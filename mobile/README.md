# Flex for Android

The native client of Flex: camera with a ghost of the reference, timeline, compare, weight and measurements, Health Connect import and reminders. Design and behaviour: [`docs/MOBILE.md`](../docs/MOBILE.md).

## Build

Requirements: Android Studio (or its bundled JDK) and the Android SDK 36.

```sh
cd mobile
# local.properties (git ignored): sdk.dir=<path to the Android SDK>
./gradlew assembleDebug    # app/build/outputs/apk/debug/Flex-<version>-debug.apk
./gradlew assembleRelease  # signed when keystore.properties exists
```

For a signed release, create `mobile/keystore.properties` (git ignored) with `storeFile`, `storePassword`, `keyAlias` and `keyPassword`. Never commit it or the keystore.

Every GitHub release also carries the APK. It is signed with the release key when the repository has these secrets, else it is a debug build:
- `ANDROID_KEYSTORE_BASE64`: the keystore file, base64 encoded (`base64 -w0 release.jks`);
- `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`.

Keep the keystore safe: Android only installs updates signed with the same key.

When `keystore.properties` exists, debug builds (Android Studio's **Run**) are signed with the release key too, so a build from Android Studio and a release APK install over each other.

## First launch

1. Install Tailscale on the phone and join the tailnet of the server. At home on the same Wi-Fi, this is optional.
2. In Flex, type the server address. Any of these works:
   - its home address, for example `http://192.168.1.10:8080`, reached through Tailscale subnet routes when away;
   - its Tailscale address, `http://100.x.y.z:8080`;
   - `https://<host>.<tailnet>.ts.net` if you use `tailscale serve`.
3. Sign in with your Flex account. The app keeps an encrypted session token, never the password.
4. Optional: **Settings → Import from Health Connect** to fill weight and body fat from your scale. After that, the sync runs on its own.
5. Optional: **Settings → Save a backup…** keeps every photo and all your data in one ZIP, on the phone or in a cloud drive such as Google Drive.

## Privacy notes

- **Gallery copies.** Shots are copied to `Pictures/Flex/<date>/` before the upload, so a failed upload loses nothing. If a cloud photo backup (Google Photos, for example) backs up that folder, exclude it there, or turn the copy off in Settings.
- **Background work.** The Health Connect sync and the reminders only contact the server over HTTPS, a Tailscale address, or a home address while a VPN is on.
- **Health Connect access** is read-only, and limited to weight and body fat.
