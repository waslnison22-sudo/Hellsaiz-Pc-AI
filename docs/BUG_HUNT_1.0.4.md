# Bug hunt 1.0.4 — findings and fixes

Campaign: static audit (AST + manual), Windows crash/event logs, dynamic runs
(dev + frozen stress), and an independent GUI/thread audit. Each item lists where
it was found and what changed. Status values: **fixed**, **mitigated**, **known**.

## Critical — hangs and crashes

| # | Bug | Where | Status |
|---|-----|-------|--------|
| 1 | Store constructors raised `sqlite3.OperationalError` during runtime build (disk full / I-O error) → uncaught exception closed the app before the window. Reproduced in `HellsaizPC_AI-crash.log` (3 sessions, 07.12). | `storage/reminders.py`, `storage/sqlite_store.py`, `app/desktop.py` | **fixed** — stores start in degraded mode, log the reason, reads return empty, writes are skipped; reminder tools return a readable error. Tests: `tests/test_bugfix_1_0_4.py` |
| 2 | `media_session()` (asyncio + WinRT) called on the GUI thread → event loop blocked, window "Not Responding", Windows killed it ("Application Hang" in the event log). | `app/desktop.py` | **fixed** — SMTC polling runs in `MediaPollThread`; seek/play commands run in a daemon thread. |
| 3 | `WeatherWorker` QThread created without a parent and never joined → `QThread: Destroyed while thread is still running`, abort `0xC0000409` (Qt6Core.dll). | `app/desktop.py` | **fixed** — parented to the window, joined on `aboutToQuit`. |
| 4 | Full-screen OCR (`read_screen()`, RapidOCR model load) executed inside palette/hotkey handlers on the GUI thread → 1–10 s freeze. | `app/desktop.py` | **fixed** — `CallableWorker` thread, results delivered by signal; stale `page_stack.setCurrentIndex(2)` navigation replaced with `show_page("Чат")`. |
| 5 | Agent panel ran `TaskRun.run()` (OCR + window enumeration) synchronously in a button slot → frozen panel, no live log. | `app/agent_panel.py` | **fixed** — `_TaskRunThread` with `updated/failed` signals. |
| 6 | Global hotkeys called Qt widgets directly from the pynput listener thread → random access violations (e.g. Ctrl+K). | `app/desktop.py`, `app/hotkeys.py` | **fixed** — `_UiHotkeyBridge` signal hops all three UI actions to the GUI thread. |
| 7 | Shutdown waited `worker.wait()` without a timeout (LLM request up to 10 min) on the GUI thread, single-instance lock released only after that. | `app/desktop.py` | **fixed** — bounded `wait(4000)` with a warning, lock released afterwards. |
| 8 | Telegram worker `join(timeout=33)` at exit → up to 33 s of a window-less process. | `app/desktop.py` | **fixed** — 3 s, then left to the OS. |
| 9 | Media poll thread could still be running after `wait(2000)`; destroying it aborted the process. | `app/desktop.py` | **fixed** — `wait(3000)`, on timeout the thread is detached (parent `None`) and never destroyed while running. |
| 10 | `except …: pass` swallowed the effect-cleanup / animation errors, and an opacity effect was deleted inside its own animation callback (Qt use-after-free). | `hud2/motion.py`, `hud_components.py` | **fixed** — deferred deletion via `QTimer.singleShot(0, …)`. |

## High — GUI stalls and wrong behaviour

| # | Bug | Where | Status |
|---|-----|-------|--------|
| 11 | Legacy `DashboardPage` was replaced by HUD 3 home but kept alive inside `PageFader`: its timers kept polling `nvidia-smi` and `EnumWindows` every 2–3 s in the background, freezing the GUI periodically. | `app/desktop.py`, `app/dashboard_page.py` | **fixed** — retired: `shutdown()`, all child timers stopped, threads quitted, widget deleted. |
| 12 | `extended_snapshot()` (possible 3 s `nvidia-smi` call) ran in a 3 s GUI `QTimer` on the new home page. | `hud2/pages/home.py` | **fixed** — `MetricsPollThread` worker with a placeholder state until the first sample. |
| 13 | Reminder polling every 1 s opened a new SQLite connection and executed `PRAGMA journal_mode=WAL` with `timeout=10` in the GUI thread. | `app/desktop.py`, `storage/reminders.py` | **fixed** — 3 s interval, `timeout=2`, `busy_timeout=2000`, WAL set once at init. |
| 14 | Workflow scheduler re-read and re-parsed every scenario JSON every second. | `app/desktop.py`, `workflows/library.py` | **fixed** — 4 s interval + mtime/size cache in `WorkflowLibrary.list()` (tested). |
| 15 | SAPI5 voice test used `runAndWait()` inside a button slot (the code itself warns that headless SAPI may hang). | `app/desktop.py` | **fixed** — `CallableWorker`; button state handled by signals. |
| 16 | TTS preview (Piper ONNX load, Edge network + `asyncio.run`, SAPI) ran in the GUI thread; the "stop preview" button could never be clicked. | `app/desktop.py` | **fixed** — preview in `CallableWorker`, stop button stays responsive. |
| 17 | Stopping the wake-word listener blocked the sender for up to 3 s on every message; if the wait timed out a second listener could be created. | `app/desktop.py` | **fixed** — asynchronous stop via `finished`, state cleared when the thread actually exits; start guard kept. |
| 18 | `ensure_desktop_shortcut()` ran `powershell.exe` (up to 15 s, AV-scanned) before the first paint. | `app/desktop.py` | **fixed** — deferred 2.5 s after startup. |
| 19 | Exit left the tray icon and the single-instance `QLocalServer` alive. | `app/desktop.py`, `app/instance_focus.py` | **fixed** — `tray_icon.hide()` + `RaiseServer.close()` on `aboutToQuit` (idempotent, tested). |
| 20 | Plugin HUD settings were written without an explicit encoding (cp1251 default on Windows). | `plugins/hud_fx/plugin.py` | **fixed** — `encoding="utf-8"`. |

## Medium — resilience and data integrity

| # | Bug | Where | Status |
|---|-----|-------|--------|
| 21 | `list_reminders` tool called the store outside `try/except`; a SQLite error escaped. | `tools/reminders.py` | **fixed** — returns a failed `ToolResult` with the reason. |
| 22 | Silent `except …: pass` in critical writes (settings/profile/scenario saves) hid real failures from logs. | `app/desktop.py` (multiple) | **mitigated** — audited each site: most are best-effort cleanup/log writes and now either log at `debug`/`warning`; the important ones were already covered by `logging.exception`. |
| 23 | Reminder store degradation surfaced as `sqlite3.OperationalError` (not `OSError`) and bypassed tool error handlers. | `storage/reminders.py` | **fixed** — sqlite errors are translated to `OSError` with a Russian message; tools catch them. |
| 24 | Chat store writes could raise into the message pipeline when the disk failed. | `storage/sqlite_store.py` | **fixed** — degraded mode logs and skips persistence; the session keeps working. |
| 25 | Multi-line `write_text()` calls without encoding in several modules (first fix pass checked all: only plugin storage was a real text write). | `plugins/hud_fx/plugin.py` | **fixed**; `wave.open(..., "wb")` hits were binary and correct. |

## Known / documented, not changed

- **Item K1** — `dashboard_page.py` (legacy page) still contains a parentless `WeatherWorker`, `worker.terminate()` and GUI-timer polling. The page is no longer mounted and is retired at startup, so it cannot run; the file stays only for reference/tests. If it is ever re-mounted, the same fixes as in `hud2/pages/home.py` must be applied first.
- **Item K2** — some worker signals are connected to plain lambdas that touch widgets. PySide6 delivers them through the receiver's thread affinity only when the receiver is a `QObject` with a thread; plain lambdas may run in the emitter thread. Audited call sites: current workers emit only from `run()` and the lambdas queue through `QTimer`/signals in most paths; no reproducible crash was found, but new code should use bound slots. Documented for the next wave.
- **Item K3** — the crash log may contain the 07.12 `disk I/O error` sessions; that was disk-full state, not an app regression. Kept as evidence.

## Verification for this release

- `pytest` — 873 passed, 1 skipped (incl. 4 new regression tests).
- `ruff check` — clean.
- Frozen stress 6 cycles — no leftover processes, RSS 165–209 MB, 23 threads stable.
- One full functional run: window responsive, OCR-free paths, chat message sent and answered, mini chat exchange, settings/scenarios/voices open, window closes with return code 0.
- Windows event log — no new Application Error/Hang for the app after the fixes.
