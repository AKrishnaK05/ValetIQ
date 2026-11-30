# Phase 1 foundation recovery

## Scope and outcome

Phase 1 restores the Android demo project, isolates Docker builds, and makes the foundation verifiable from declared inputs. It addresses D4 and D6 and the foundation portions of Q2 and Q3 in the [original audit](../audits/REPOSITORY_AUDIT.md). The baseline revision was `6cceef2`. The work remains unstaged for review.

## Source recovery and project structure

Before making edits, `git ls-files --others --ignored --exclude-standard -- frontend/valet_app` identified five existing source files outside generated directories. `git check-ignore -v` attributed every one to the original `lib/` pattern. Each file was copied to an external temporary directory and matched with `Get-FileHash` (SHA-256). All five were compared with the backup again after validation.

Backup directory on the audit workstation is `C:\Users\adwai\AppData\Local\Temp\ValetIQ-flutter-backup-d1c7e5a9-755d-48af-8e78-2773dd528e38`. The backup preserves repository-relative paths:

- `frontend/valet_app/lib/main.dart`
- `frontend/valet_app/lib/screens/home_screen.dart`
- `frontend/valet_app/lib/screens/login_screen.dart`
- `frontend/valet_app/lib/screens/task_detail_screen.dart`
- `frontend/valet_app/lib/services/api_client.dart`

The original tracked Flutter project consisted of `analysis_options.yaml`, `pubspec.yaml`, `pubspec.lock`, and `test/widget_test.dart`. The local sources existed outside Git and no native runners existed. The proposed tree adds `lib/`, `.metadata`, and `android/`. Android is the declared demonstration target. iOS, desktop, and web runners remain outside this phase.

The runner was generated under a separate temporary directory with `flutter create --template app --platforms android --org com.valetiq --project-name valetiq_valet_app --no-pub <temp-scaffold>`. Only the Android runner and Flutter metadata were copied. The Android files include Gradle Kotlin DSL settings, Gradle properties, wrapper scripts and JAR, main activity, manifests, launcher icons, launch drawables, and theme resources. Host-specific `local.properties` and IDE files were excluded. The runner application ID is `com.valetiq.valetiq_valet_app`. Debug-only cleartext support allows the existing HTTP API client to reach a local demo backend. The app logic, existing widget test, and manifest dependency inputs were preserved byte for byte.

When ultimately staging on Windows, record the Unix wrapper as executable with `git add --chmod=+x -- frontend/valet_app/android/gradlew` and verify mode `100755` in the index. `.gitattributes` keeps its checkout line endings compatible with POSIX.

## Repository and dependency changes

| Change | Paths and behavior |
| --- | --- |
| Created | `.dockerignore`, `.gitattributes`, `backend/requirements-inference.txt`, `frontend/valet_app/.metadata`, `frontend/valet_app/android/` (22 runner files), `docs/audits/REPOSITORY_AUDIT.md`, and this report. |
| Recovered for tracking | The five `frontend/valet_app/lib/` files listed above now appear in `git ls-files --others --exclude-standard`. |
| Modified | `.gitignore`, `.github/workflows/ci.yml`, `README.md`, `backend/requirements.txt`, and both Dockerfiles under `infrastructure/docker/`. |
| Pending removal from tracking | `frontend/admin_dashboard/tsconfig.tsbuildinfo` and `frontend/customer_web/tsconfig.app.tsbuildinfo` are unstaged deletions. Future builds can regenerate these as ignored files after the deletions are committed. |

The Git rules now exclude local environment variants, signing material, database sidecars, TypeScript build metadata, Android and iOS caches and generated files, Spark checkpoints, Airflow runtime data, and IDE and temporary artifacts. Existing exclusions continue to cover virtual environments, Python caches, logs, React dependencies and build output, uploads, and generated datasets. The sample environment file and both npm lockfiles and Flutter lockfile remain tracked. The three Joblib models and existing research artifacts were preserved.

Docker's root context uses an allowlist for backend application code, runtime requirements, inference code and artifacts, dashboard inputs, and nginx configuration. It applies additional exclusions inside allowed source directories. Both Dockerfiles copy explicit inputs. The admin build runs `npm ci` and copies only required source and configuration. The backend uses requirements files and packages the OpenMP runtime needed by its Linux inference stack. No host database, uploads, environment file, frontend build output, virtual environment, or developer package tree is required.

Local setup, GitHub Actions, and the backend image now use `backend/requirements.txt` and `backend/requirements-inference.txt`. Inference pins match the local baseline for LightGBM, scikit-learn, SciPy, Joblib, pandas, and NumPy. The clean image exposed missing Greenlet, bcrypt, and email-validator imports. The shared requirements now select the SQLAlchemy async extra at the locally tested 2.0.47, the locally installed bcrypt 5.0.0, and the Pydantic email extra. No model or training code changed. Other backend dependencies retain their declared minimum versions and transitive resolution can still vary by platform and build date. The image and Python test job currently share one install input, including test dependencies. The data generator uses its separate requirements and belongs to later data-stack validation. No dependency-advisory or image security scan was performed.

Both web apps use their existing npm lockfile with `npm ci` in CI and in the documented setup. Local verification used Node 20.19.0 and npm 10.8.2. Backend CI and the image use Python 3.11, and local tests used Python 3.11.5. Flutter CI now targets Flutter 3.41.1 with Dart 3.11.0 and enforces the existing lockfile. The prior Flutter 3.24 CI version predates the Dart range recorded in that lockfile.

## Regression evidence

| Check | Command | Result |
| --- | --- | --- |
| Local backend | `python -B -m pytest -p no:cacheprovider -q backend/tests` | 11 passed in 47.52 s, compared with 11 in the original baseline. Temporary SQLite and redirected test media were used. |
| Python syntax | `ast.parse` on each `git ls-files '*.py'` result | 93 files parsed, matching the baseline. |
| Admin web | `node node_modules/typescript/bin/tsc --noEmit --incremental false -p tsconfig.json` and `npm run build` | Type check and production build passed. Vite built in 14.54 s. |
| Customer web | `node node_modules/typescript/bin/tsc --noEmit --incremental false -p tsconfig.app.json` and `npm run build` | Type check and production build passed. Vite built in 18.19 s. |
| Flutter dependencies | `flutter pub get --enforce-lockfile` | Passed with the existing lockfile. |
| Flutter analysis | `flutter analyze --no-pub` | No issues. |
| Flutter widget test | `flutter test --no-pub` | 1 passed. |
| Android APK | `flutter build apk --debug --no-pub` | Passed. `frontend/valet_app/build/app/outputs/flutter-apk/app-debug.apk`, 145,068,266 bytes. SHA-256 `2FCDFBFDFD3DA1552F83077F4973DC35324E696D7F43CA80816C8125BEF0B691`. |
| Compose | `docker compose --env-file .env.example [--profile full] config --quiet` | Both configurations passed. |
| Docker context | `docker build --output type=local,dest=<temp-dir> -f - .` with an inline `FROM scratch` and `COPY . /` | Export contained 68 files. Required app inputs and all three models were present. The local environment, database, data directories, host dependencies, generated web output, and unrelated clients were absent. |
| Docker images | `docker compose --progress quiet --env-file .env.example --profile app build backend admin_dashboard` | Both images built with the final context rules. |
| Backend image smoke | `docker run --rm --network none valetiq-backend python -B -c <import-and-load-check>` | Application import and all three existing Joblib artifact loads passed. The smoke check did not start the app lifespan. |
| Backend tests in image | `docker run --rm --network none --mount type=bind,source=<backend-tests>,target=/audit_tests,readonly valetiq-backend python -B -m pytest -p no:cacheprovider -q /audit_tests` | 11 passed in 39.24 s. Pytest emitted one asyncio fixture-loop configuration deprecation warning. |

Git checks included `git diff --check`, `git status --short --untracked-files=all`, `git diff --cached --stat`, and checks for unchanged lockfiles, widget test, and model artifacts. Source preservation was verified against the external backup. The working tree has six modified tracked files, two unstaged generated-file deletions, and 33 untracked files including the recovered source and Android runner. No Git index changes, commits, pushes, or merges were made.

## Remaining verification and Phase 2 prerequisites

`flutter doctor -v` reported Android SDK and build tools 36.1.0, Android Studio JDK 21, emulator tooling, and some unaccepted SDK licenses. This workstation still produced the debug APK. A clean workstation needs Flutter 3.41.1, a compatible JDK, the Android packages selected by the runner, and any required license acceptance. The runner uses Gradle 8.14, Android Gradle Plugin 8.11.1, and Kotlin 2.2.20. There was no connected Android device in the doctor result, so installation, LAN networking, and the end-to-end physical-device journey remain unverified. Debug APK output and the local backup both remain outside the proposed Git changes.

Phase 2 should start with a disposable PostgreSQL and Redis environment, a decision on supported existing database volumes, a single migration and bootstrap path, explicit production configuration, and a packaged customer web service. Add isolated startup and QR journey checks before changing real deployment state. Production startup, tenant/auth changes, live data integration, training and model scores, optimization integration, and BI remain future work.
