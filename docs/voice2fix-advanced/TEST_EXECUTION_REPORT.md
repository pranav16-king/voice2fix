# Test Execution Report

## Verification scope

These checks were run after the latest feature changes in the local working tree.

| Check | Result | Scope |
|---|---|---|
| Frontend TypeScript check | Passed | Current working tree after the extension updates |
| Frontend regression suite | Passed: 20 files, 76 tests | Serial run (`--maxWorkers=1`) against the final working tree, including dependency editing, parent-owner assignment, guided policy fields, and voice-report coverage |
| Frontend production build | Passed with non-blocking bundle-size warning | Final working tree; largest JS chunk is about 607 kB minified |
| Python syntax check | Passed | `python -m compileall -q backend/app` |
| `git diff --check` | Passed | Current working tree at last check |
| Backend runtime tests | Blocked before collection | The active Python environment lacks `mongomock`; the available project virtual environment lacks `pytest`. A direct service import also stops at missing `deep_translator`. No backend integration assertions ran. |
| Replay snapshot smoke check | Passed | First snapshot replayed and an edited state was detected by the hash-chain check |
| Flutter tests | Blocked | The Flutter CLI (`flutter --version` and `flutter test --no-pub`) stalled without output in this environment; the mobile hand-off change is not covered by a completed Flutter test run. |

No live database, AI provider, WhatsApp, email, media storage or external service was exercised. Run backend tests in the project environment with `mongomock` and stage the data-dependent flows before release.
