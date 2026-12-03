# BABLOO Mobile (Android + iOS)

Cross-platform Expo Development Build client for the BABLOO Personal AI Operating System.

## Architecture
- **React Native + Expo TypeScript (`src/`):** Holographic AI core, bilingual (English & Tamil) voice router, pairing, device controls, permissions, notifications, and memory management.
- **Android Native Kotlin (`android/app/src/main/java/com/babloo/mobile/`):**
  1. `DeviceActionEngine` (`DeviceActionEngineModule.kt`, `BablooForegroundService.kt`)
  2. `NotificationIntelligence` (`NotificationIntelligenceModule.kt`, `BablooNotificationListenerService.kt`)
  3. `AppLauncher` (`AppLauncherModule.kt`, `PriorityApps.kt`)
  4. `PermissionManager` (`PermissionManagerModule.kt`)
  5. `ScreenControl` (`ScreenControlModule.kt`, `BablooAccessibilityService.kt`)
  6. `VoiceCommandRouter` (`VoiceCommandRouterModule.kt`)
- **iOS Native Swift (`ios/BABLOO/`):**
  - `BablooDeviceModule.swift` (UIDevice battery, FileManager storage, Apple URL schemes)
  - `BablooSecurityModule.swift` (Face ID / Touch ID + Keychain)
  - `BablooAppIntents.swift` (Siri Shortcuts / AppIntents)

## Windows Installation & Test Commands
```powershell
cd C:\Users\ADMIN\Downloads\BABLOO\mobile
npm install
npx tsc --noEmit
npx jest
```

## Android Emulator Commands
1. Start backend on host (`127.0.0.1:8000`); Android emulator reaches it via `http://10.0.2.2:8000`.
2. Boot AVD (`Medium_Phone_API_37.0`) and build native Expo dev client:
   ```powershell
   & "$env:LOCALAPPDATA\Android\Sdk\emulator\emulator.exe" -avd Medium_Phone_API_37.0
   cd C:\Users\ADMIN\Downloads\BABLOO\mobile
   npx expo prebuild --platform android
   npx expo run:android
   ```

## Physical Android Device Instructions
1. Enable **Developer Options** and **USB Debugging** on the Android phone.
2. Connect via USB and verify with `adb devices`.
3. Reverse backend port or point Server URL to your PC's LAN IP (`http://<PC_LAN_IP>:8000`):
   ```powershell
   adb reverse tcp:8000 tcp:8000
   npx expo run:android --device
   ```
4. Manually grant **Notification Access** and (optionally) **Accessibility Service** inside Android Settings when prompted by `PermissionManager`.

## iOS Build Instructions (macOS / Xcode or EAS Build)
iOS native Swift builds require macOS + Xcode (cannot be compiled natively on Windows):
```bash
cd mobile
npx expo prebuild --platform ios
cd ios && pod install && cd ..
npx expo run:ios
```
Or via Expo Application Services (EAS) from Windows:
```powershell
npx eas build --platform ios --profile development
```
