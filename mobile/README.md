# AIRU Mobile (Capacitor)

This folder prepares AIRU for App Store / Play Store distribution using Capacitor.

## 1) Prerequisites

- Node.js 20+
- Android Studio (for Android build)
- Xcode on macOS (for iOS build)
- Deployed AIRU web URL (HTTPS)

## 2) Configure server URL

Run:

```bat
configure_mobile.bat
```

or edit `mobile/capacitor.config.json` directly:

- `appId` (do not change after store release)
- `appName`
- `server.url` (must be your deployed HTTPS URL)

## 3) Setup project

Run:

```bat
setup_mobile.bat
```

This will:

1. install npm packages
2. validate `capacitor.config.json`
3. copy `../webapp` to `mobile/www`
4. run `npx cap sync`
5. add Android/iOS platforms

## 4) Build apps

- Android:
  - `npx cap open android`
  - Build AAB in Android Studio
- iOS (macOS):
  - `npx cap open ios`
  - Archive in Xcode and upload to App Store Connect

## 5) Update web assets after UI/API changes

Run:

```bat
sync_web_assets.bat
```
