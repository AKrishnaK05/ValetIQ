# ValetIQ Crew — Android Runtime Acceptance Report

**Date:** 2026-12-03  
**Frontend Worktree:** `C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ-ui` (`ui/phase-01-design-system`, checkpoint `7da921c` + Android runtime fixes)  
**Engineering Baseline:** `84ec172` (Engineering Phase 3, isolated disposable stack `valetiq_gate1` on `http://127.0.0.1:15173`, `adb reverse tcp:15173 tcp:15173`)  
**Target Device:** Android Emulator `emulator-5554` (`sdk gphone64 x86 64`, Android 16 / API 36, `1080x2424`)

---

## 1. Environment & APK Build Verification

- Built debug APK with explicit local API override (keeping release TLS intact; debug-only `android:usesCleartextTraffic="true"` in `android/app/src/debug/AndroidManifest.xml`):
  - `flutter build apk --debug --dart-define=VALETIQ_API_BASE_URL=http://10.0.2.2:15173/api/v1`
- Installed on `emulator-5554` as `com.valetiq.valetiq_valet_app` after freeing emulator `/data` cache (`pm trim-caches`) to resolve `INSTALL_FAILED_INSUFFICIENT_STORAGE`.
- Granted runtime permissions (`CAMERA`, `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`) and injected simulated emulator GPS coordinates (`adb emu geo fix 77.2110 28.5360`).

---

## 2. Runtime Defects Found & Fixed

1. **Stale `assignmentStatus` after Dashboard Accept (`crew_dashboard_screen.dart`):**
   - **Symptom:** Tapping `Accept Collection Task` on the Next Task dashboard accepted the assignment on the backend (`ACCEPTED`) and navigated to `CrewTaskDetailScreen` with the pre-accept `CrewAssignment` object (`ASSIGNED`), causing a second `Accept Assignment` tap to fail with `Assignment already in state ACCEPTED`.
   - **Fix:** Updated `_acceptAndOpen` to pass the refreshed `CrewAssignment` (or `assignmentStatus: 'ACCEPTED'` fallback) into `CrewTaskDetailScreen` so it opens directly on the Vehicle Inspection & Receipt workflow.
2. **Multipart Inspection Photo MIME Type (`api_client.dart`, `pubspec.yaml`):**
   - **Symptom:** Uploading a gallery JPEG via `http.MultipartFile.fromBytes` defaulted to `application/octet-stream`, causing the backend to reject it with `Only JPEG, PNG and WebP are permitted`.
   - **Fix:** Added `http_parser` and inferred `image/jpeg`, `image/png`, or `image/webp` `MediaType` from the filename in `uploadPhotoBytes`.

---

## 3. End-to-End Android Runtime Verification

| Workflow / Check | Result | Evidence / Notes |
| --- | --- | --- |
| Login & Theme Toggle | PASS | Unprefilled sign-in, Nighttime & Daylight toggle (`crew_android_01_login_dark.png`, `crew_android_02_next_task_daylight.png`) |
| Session Restoration (`am force-stop`) | PASS | Relaunched directly into authenticated Next Task dashboard (`SYNCED`, `AVAILABLE`) |
| Availability & Simulated GPS | PASS | `ON_BREAK` <-> `AVAILABLE` toggle; Google Location Accuracy enabled; `GPS: ACTIVE TRANSIT · 0s ago (±5m)` via `adb emu geo fix` (simulated emulator input) |
| Real Cross-Client Collection | PASS | Guest (`http://127.0.0.1:15173/valet/REST-A`) registered `KA05CR9717` (`VIQ-24F3846A36D588A1`); Crew accepted, inspected (`100%` fuel), uploaded synthetic JPEG via Android Photo Picker (`Inspection photo uploaded cleanly.`, `crew_android_04_inspection.png`), confirmed receipt & bay allocation (`Facility A · Zone A / Row 1 / Slot 06`), and confirmed parked (`crew_android_05_parking.png`) |
| Real Cross-Client Retrieval & OTP Handover | PASS | Guest clicked `Retrieve My Vehicle` -> Crew received `RETRIEVAL` task (`crew_android_06_retrieval.png`) -> `Start Retrieval` -> `Mark Ready for Pickup` -> Guest displayed 6-digit OTP -> Crew verified OTP (`crew_android_07_otp.png`) -> `RETRIEVAL · COMPLETED` (`crew_android_08_completed.png`) & Guest submitted feedback |
| Shift Metrics & Offline Recovery | PASS | Shift Metrics updated (`Completed assignments: 2`); `svc wifi disable` / `svc data disable` triggered `OFFLINE` badge & amber banner (`crew_android_09_offline.png`), recovering to `ONLINE` / `SYNCED` on restore |
| Clean Sign Out | PASS | `Sign Out?` confirmation returned to unprefilled Login screen |

---

## 4. Regression Checks After Final Edit

- `flutter analyze`: **No issues found!**
- `flutter test`: **15/15 passed** (`api_client_v3_test.dart`, `crew_workflows_test.dart`, `design_system_test.dart`, `widget_test.dart`) — including assignment-state hydration, multipart MIME handling (`.jpg`, `.png`, `.webp`, `.txt`, misleading `.jpg`), offline empty-state & disabled availability mutations, and `320x568` at `1.5x` font scale layout.
- `flutter build apk --debug`: **Built cleanly**

---

## 5. Final UX & Runtime State Polish Pass

- **Brand & Palette Consistency:** Added geometric `ValetBrandMark` (`CustomPainter`) to Login and Dashboard header; unified `ValetTheme` (`chipTheme`, `switchTheme`, `outlinedButtonTheme`, `inputDecorationTheme`, `navigationBarTheme`) across Nighttime and Daylight themes.
- **Human-Readable Enums & Task Hierarchy:** Mapped backend enums (`Available`, `On break`, `Off duty`, `Collection assigned`, `Parking assigned`, `Ready for pickup`, `Completed`), added context-specific app bar titles (`Vehicle inspection`, `Parking assignment`, `Vehicle retrieval`, `Secure handover`), and displayed selectable ticket IDs (`Ticket: VIQ-...`).
- **Plate Hydration & Location Hierarchy:** Hydrated authoritative plate/model/bay via `GET /sessions/{id}` on the dashboard (eliminating `PENDING PLATE` when available, falling back to `Plate unavailable`); elevated `Bay 06` (`ValetTypography.bayNumber`), distinguished retrieval `From:`/`To:`, prioritized `PICKUP DESTINATION` when ready, and removed movement instructions after completion.
- **Offline Safety, GPS Lifecycle & Release Config:** Added `"Last confirmed: No active tasks. Reconnect to check for new assignments."`, disabled offline availability/task mutations, distinguished `GPS: Dispatch standby` vs `GPS: Active transit` vs `GPS: Ready (paused)` (stopping timers on completion and logout), and restricted custom origin editing (`CrewConfig.allowCustomOriginOverride`) to debug or explicitly authorized builds (`HTTPS` enforced in release).
- **Inspection & OTP Usability:** Added `Empty` fuel preset, hid numeric fuel input unless `Custom` is selected, enforced `digitsOnly` numeric OTP keyboard + duplicate-submit guard, and verified `SafeArea` + scroll behavior.
- **Post-Polish Emulator Screenshots (`Medium_Phone_API_36.1`, Android 16 / API 36):** `crew_polish_01_login_dark.png`, `crew_polish_02_next_task_daylight.png`, `crew_polish_03_inspection.png`, `crew_polish_04_parking.png`, `crew_polish_05_retrieval.png`, `crew_polish_06_otp.png`, `crew_polish_07_completed.png`, `crew_polish_08_offline.png`.

---

## 6. Remaining Physical-Device Boundary

- GPS coordinates (`adb emu geo fix`) and camera/gallery media (`test_car.jpg` via Android Photo Picker) were **simulated emulator inputs**, not physical hardware sensor/camera measurements. Physical Android hardware field verification (real camera autofocus/low-light, cellular handoff, and real GPS drift) remains outside emulator scope.
