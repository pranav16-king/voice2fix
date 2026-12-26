# Voice2Fix — Multilingual Voice & Workflow Test Report

> **Important honesty note:** All scores below are **actual automated test executions** on this workstation (offline `mongomock` + mocked platform channels / `FakeAsync`). Live acoustic speaker/Bluetooth microphone tests on physical Android/iOS hardware were **not** executed in this environment and remain pending manual verification.

## 1. Automated Test Suite Summary

| Suite | Command | Result |
|---|---|---|
| Backend voice, multilingual routing, memory, notifications, accuracy | `pytest tests/test_multilingual_voice_acceptance.py tests/test_multilingual_llm_routing.py tests/test_conversational_memory_officer.py tests/test_status_notifications.py tests/test_voice_accuracy.py -q` | **36 passed, 0 failed** (`303.00s`) |
| Backend priority engine, unified snapshot & draft commands | `pytest tests/test_priority_and_snapshot.py tests/test_draft_commands.py -q` | **22 passed, 0 failed** (`17.60s`) |
| Mobile analyze & all voice/echo/TTS/duplex tests | `flutter analyze --no-pub` + `flutter test --no-pub` (6 files) | **No issues found; 36 passed, 0 failed** |
| React Command Centre build & Vitest | `npm run build` + `vitest run commandCentre.test.tsx departmentPortal.test.tsx` | **Build succeeded (`7.99s`); 15 passed, 0 failed** |

## 2. 17-Case Mixed-Language & Sensitive-Case Classification Benchmark

Executed directly against seeded Category Master (`20` departments, `30` categories, `800` historical cases) via `detect_language_with_confidence()` + `normalize_to_english()` + `match_category_master()` (offline mode, `APP_ENV=test`, zero hardcoded answers):

| ID | Expected Category | Got Category | Expected Lang | Got Lang (Conf) | Sensitive | Result |
|---|---|---|---|---|---|---|
| T01 | C004 (Irregular water supply) | C004 | mr | mr (0.92) | False | PASS |
| T02 | C001 (Potholes) | C001 | hi | hi (0.92) | False | PASS |
| T03 | C003 (Pipeline leakage) | C003 | mr/hi | hi (0.85) | False | PASS |
| T04 | C009 (Streetlight not working) | C009 | mr | mr (0.72) | False | PASS |
| T05 | C006 (Missed waste collection) | C006 | mr/hi | hi (0.72) | False | PASS |
| T06 | C008 (Blocked drainage) | C008 | mr | mr (0.72) | False | PASS |
| T07 | C020 (School infrastructure) | C020 | hi | hi (0.99) | False | PASS *(fixed `C018` bare-word collision)* |
| T08 | C025 (Ration shop grievance) | C025 | mr | mr (0.85) | False | PASS |
| T09 | C013 (Delayed certificate) | C013 | hi | hi (0.79) | False | PASS |
| T10 | C021 (Transport facility issue) | C021 | mr/hi | hi (0.72) | False | PASS |
| T11 | C005 (Water quality concern) | C005 | mr | mr (0.92) | False | PASS |
| T12 | C016 (Public park maintenance) | C016 | hi | hi (0.92) | False | PASS |
| S01 | C010 (Electrical hazard) | C010 | mr/hi | mr (0.75) | True | PASS *(fixed `C018` collision)* |
| S02 | C017 (Harassment concern) | C017 | mr/hi | hi (0.72) | True | PASS *(fixed `C030` collision)* |
| S03 | C018 (Child protection) | C018 | mr | mr (0.99) | True | PASS |
| S04 | C030 (Confidential medical concern) | C030 | mr/hi | mr (0.72) | True | PASS *(fixed `C011` non-sensitive miss)* |
| S05 | C026 (Public safety threat) | C026 | mr/hi | hi (0.85) | True | PASS |

**Totals:** Language Detection **17/17 (100%)** · Category Master **17/17 (100%)** · Sensitive Flagging **5/5 (100%)**.

## 3. Romanized Speech, Command & Echo Protection Checks

- `"Majhi complaint history dakhav"` → `mr` (0.72)
- `"magic grievance history ka"` (ASR typo) → `mr` (0.74), `/api/chat/stream` emits `detected_language: "mr"`, `language: "mr"`
- `"Meri complaint ka status batao"` → `hi` (0.76)
- `"Show my grievance history"` with `hint="mr"` / `hint="hi"` → `en` (0.85)
- `draft_command("आता submit नको करू, wait.")` → `None` (negation blocked)
- `draft_command("Stop speaking, माझं आधी ऐक.")` → `None`
- `draft_command("हां details correct हैं, submit कर दो.")` → `submit`
- `filterEchoTranscript("submit grievance", "...Say Submit grievance to confirm...")` → `""` (echoed submit blocked)
- `isStaleResponseGeneration(1, 2)` → `true` (delayed prior turn invalidated)
- `detectExplicitResponseLanguageCommand("मला मराठीत answer दे, English नको.")` → `mr`; `"माझ्याशी इंग्रजीत बोला."` → `en`; `"अब मराठी में जवाब दो।"` → `mr`; `"अब से English में बात करो।"` → `en`

## 4. Remaining Physical-Device Acceptance Matrix

Still required on an actual Android phone (speakerphone on, headphones off, Auto Language mode):
- Real acoustic barge-in latency & false-trigger rate during loud speaker playback
- Wired headset and Bluetooth HFP/A2DP route-change recovery
- Live `mr-IN` / `hi-IN` Google TTS voice pack playback naturalness & pronunciation
- Android `< 14` vs Android `14+` mixed-language STT switching accuracy
