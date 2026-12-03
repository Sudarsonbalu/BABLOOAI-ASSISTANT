# BABLOO — Platform Limitations & Security Constraints

BABLOO strictly respects operating-system permissions, sandboxes, and hardware boundaries. The following constraints shape the architecture:

## 1. Android (`BABLOO Mobile` — Expo Dev Build + Kotlin)
- **Expo Go Incompatibility:** Custom Kotlin native modules (`AccessibilityService`, `NotificationListenerService`, foreground services) cannot run inside Expo Go. Requires an **Expo Development Build** (`npx expo prebuild` + Android SDK / ADB).
- **Explicit Manual Permission Grants:**
  - `AccessibilityService` (UI automation/screen actions) and `NotificationListenerService` (reading notifications) cannot be granted via standard runtime dialogs; the user must manually enable them in Android Settings.
  - Play Store policies heavily restrict `AccessibilityService` usage if distributed publicly.
- **Restricted System Toggles:** Modern Android (API 29+) blocks third-party apps from silently toggling Wi-Fi, Mobile Data, Airplane Mode, or GPS without Device Owner / root privileges. BABLOO must route these to Android Settings panels or use official APIs (`Settings.Panel`).
- **Background Execution & Doze:** Android kills background WebSockets and audio listeners aggressively. A persistent **Foreground Service** with a visible notification is mandatory for always-on connectivity and wake-word listening, impacting battery life.

## 2. Windows (`BABLOO Desktop` & `BABLOO Vision`)
- **UAC & UIPI Elevation Boundary:** A standard (non-admin) Python agent cannot send input or automate UI elements of elevated (Administrator) windows (e.g., Task Manager, elevated terminals) due to User Interface Privilege Isolation (UIPI).
- **Secure Desktop / Lock Screen:** Windows isolates the Lock Screen and UAC prompts on a separate Secure Desktop; automation and webcam capture cannot operate there.
- **Multi-Monitor DPI Scaling:** Raw screen-coordinate clicking breaks across mixed-DPI monitors. `BABLOO Desktop` must prefer **Windows UI Automation (`uiautomation`)** control trees over pixel coordinates.
- **Webcam Exclusive Lock (`BABLOO Vision`):** On Windows, if another app (e.g., Zoom, Teams, OBS) holds an exclusive lock on the webcam, OpenCV/MediaPipe capture will fail gracefully; `BABLOO Vision` must detect camera-in-use and emit `vision.unavailable` rather than crashing.
- **Antivirus / SmartScreen:** Scripts or unsigned executables performing global hotkeys or UI automation may trigger heuristic warnings; keep actions scoped, whitelisted, and transparent.

## 3. Web (`BABLOO Web` — React + Three.js / R3F)
- **Browser Sandbox:** Web apps have zero direct access to the local filesystem, OS processes, or Windows/Android controls. All device actions must proxy through the FastAPI backend to an authenticated Desktop or Mobile node.
- **Audio Autoplay Policy:** Browsers block uninitiated `AudioContext` / TTS playback until the user interacts with the page (click/tap). The Web HUD must include an explicit "Activate Audio / Voice Link" interaction.
- **Mic / Camera Context:** `navigator.mediaDevices.getUserMedia` requires `https://` or `localhost`.
- **WebGL Performance:** Complex Three.js shaders + post-processing bloom can strain integrated GPUs or mobile browsers; provide adaptive quality presets (`High` / `Balanced` / `Low`).

## 4. AI, Speech & Observed Local Environment
Based on inspecting `c:\Users\ADMIN\Downloads\BABLOO`:
- **Installed:** `Python 3.14.7`, `Node.js v24.19.0`, `npm 11.17.0`.
- **Not currently in PATH:** `git`, `ollama`, `adb`.
- **Python 3.14 Wheel Compatibility:** Many speech/vision/ML packages (e.g., `onnxruntime`, `mediapipe`, `faster-whisper`, wake-word engines) often lag behind brand-new Python minor releases (`3.14`) for prebuilt Windows wheels. **Recommendation:** Use a dedicated **Python 3.11 or 3.12** virtual environment for `backend/` and `desktop/` ML/audio/vision dependencies, or verify wheel availability before locking dependencies.
- **Local LLM Hardware:** Running Ollama models locally requires sufficient RAM/VRAM (8GB+ RAM for small quantized models, 16GB+ recommended for responsive tool-calling).
