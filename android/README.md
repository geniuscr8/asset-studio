# Asset Studio - Android APK wrapper

A minimal WebView shell around the client-side tool (`debug/index.html`).
The HTML is copied into the APK assets at build time (with the CDN references
rewritten to the vendored JSZip + Font Awesome), so the app works fully offline.

- `MainActivity.java` - WebView, file chooser (multi-file), native download bridge
- `app/src/main/assets/vendor/` - JSZip and Font Awesome (offline copies)

## Build

Requires JDK 17, Android SDK 35 and Gradle 8.10+:

```bash
cd android
gradle assembleDebug
# APK: app/build/outputs/apk/debug/app-debug.apk
```

Or grab the `asset-studio-debug-apk` artifact from GitHub Actions
(the `Android APK` workflow builds it on every push that touches `android/`
or `debug/index.html`).

## Install

```bash
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Exports (ZIP, CSS, JS, individual assets) are saved to the device's
`Download` folder through the native bridge.
