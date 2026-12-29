# Hamrah Houshmand — Development version 1.5.0

A Persian-language learning app for grades 1–9. The primary UI and offline learning logic live in `app/src/main/assets/index.html`; the Android WebView shell is implemented in Kotlin.

## Implemented features
- Dashboard and local activity statistics.
- Grade and subject selectors for grades 1–9.
- Algorithmic weekly planner with available days, study time, homework allowance, study blocks and breaks.
- Higher scheduling priority for weak subjects and unresolved mistakes, while retaining rotation across other subjects.
- Manual plans with search, filters, edit, delete and reopen actions.
- Session review with actual minutes and self-rated understanding; automatic remedial review sessions.
- Native Android study reminders, subject to notification permission.
- Mistake tracking connected to planning and review.
- Personal academy for topics and user-maintained question banks.
- Practice quiz generation from the limited sample bank and personal bank, including short-answer questions.
- Academy tests, timers, automatic objective grading and manual scoring for written answers.
- JSON import/export for personal question banks.
- Reports combining quiz-builder and academy results, with CSV export.
- Limited offline solver for arithmetic expressions, percentages, square roots and simple linear equations.
- Experimental Persian/English OCR text extraction. Internet is required to load OCR resources; extracted text must be reviewed.
- Rule-based offline study advisor, language exercises, spaced-repetition flashcards, focus timer, goals, notes and history.
- Local JSON backup and restore.
- Persistent local SQLite storage in the Android app.
- Native Android file picker for imports and exports.
- Android Back navigation returns from app pages to the dashboard.
- GitHub Actions validates inline JavaScript syntax before building the APK.

## Current limitations
1. OpenAI API is not connected. Free-form AI tutoring and model-based advising are not active. A future integration must use a secure backend; never embed an API key in the HTML or APK.
2. The built-in question bank is limited and sample-only. A complete, verified, official textbook-aligned bank for all grades and chapters is not included.
3. Full lesson content for every subject and chapter is not included; the academy currently provides tools to organize and track learning.
4. OCR extracts text only. AI-based conceptual solving of arbitrary images is not active, and OCR quality depends on image clarity.
5. Android reminders require user permission and may be delayed by device power-management policies. Cloud sync and automatic reminder restoration after device reboot are not implemented.
6. Learner data is stored locally. Use the JSON backup to transfer it; clearing app data can remove local records.
7. The app has not yet undergone full physical-device testing across all workflows or usability testing with students.

## Build the debug APK
The **Build Android APK** GitHub Actions workflow runs on pushes to `main`. It checks inline JavaScript syntax and then runs `assembleDebug`. After a successful run, download the `hamrah-houshmand-debug-apk` artifact from that run. This is a debug build; public release requires a separately signed release build and security review.

## Main files
- `app/src/main/assets/index.html` — UI and learning logic.
- `app/src/main/java/com/hamrah/houshmand/MainActivity.kt` — Android WebView shell.
- `app/src/main/java/com/hamrah/houshmand/NativeStorage.kt` — SQLite, file export and reminder scheduling.
- `app/src/main/java/com/hamrah/houshmand/PlanReminderReceiver.kt` — native study reminder notifications.
- `app/src/main/AndroidManifest.xml` — Android permissions and components.
- `.github/workflows/build-apk.yml` — JavaScript validation and APK build.
