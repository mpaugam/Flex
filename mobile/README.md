# Flex for Android

A native client of the Flex API, reached over Tailscale. The plan and the next steps are in `../docs/MOBILE.md`.

Stack: Kotlin, Jetpack Compose, Material 3, Retrofit, Moshi, OkHttp, CameraX. minSdk 28.

## Build

Requirements: Android Studio (or its bundled JDK) and the Android SDK 36.

```sh
cd mobile
# local.properties (git ignored): sdk.dir=<path to the Android SDK>
./gradlew assembleDebug    # app/build/outputs/apk/debug/Flex-<version>-debug.apk
./gradlew assembleRelease  # signed if keystore.properties exists (git ignored)
```

`keystore.properties` holds `storeFile`, `storePassword`, `keyAlias` and `keyPassword`. Never commit it or the keystore.

## First launch

1. Install Tailscale on the phone and join the same tailnet as the server.
2. In Flex, type the server address:
   - `http://100.x.y.z:<port>`: the server's Tailscale IP. The traffic is encrypted by WireGuard.
   - or `https://<host>.<tailnet>.ts.net`: run `tailscale serve` on the server.
3. Sign in with your Flex account. The app keeps a session token, never the password.

## Screens (0.1)

- **Timeline:**
  - one slot at a time (tabs or swipe), each photo aligned exactly as on the web;
  - a slider over the dates;
  - Ghost, to overlay the previous photo;
  - the framing hints.
- **New session:**
  - the camera, with the slot's reference photo as an adjustable ghost;
  - a level that turns green when the phone is straight;
  - timer (3 or 10 s), front or back camera;
  - Front, Back, Side and Extra in a row, then one upload dated today.
- **Settings:** server, version, account, sign out.
