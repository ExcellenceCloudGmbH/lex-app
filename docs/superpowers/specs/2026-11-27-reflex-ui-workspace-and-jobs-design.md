# The lex.ui tool workspace and the fuller `@ui.job` — design

**Date:** 2026-11-27
**Status:** Built on this branch; the sections below record the rulings made during the build.
**Lands as:** a new lex-app PR from `feat/reflex-ui-workspace`, built on top of #917 (`feat/reflex-ui-forms`).
**Depends on:** #917 (lex.ui pages, actions, jobs, `ui.private`); #907 (sign-in through lex-app and its session cookie).

---

## 1. Summary

Two generic lex.ui pieces for tools that work on a person's behalf:

- **`ui.workspace`**, a holding area on the server for one tool's working data, per browser tab and signed-in
  person. It holds plain Python values and staged files, lets one operation run at a time, and serves its
  files as downloads only to its owner.
- **New options on `@ui.job`**: a review the person confirms with a one-time key, named claims, `ui.Stopped`
  between units, a recorded outcome with an `on_end` handler, and a notice when the server restarted mid-run.

A job without the new options behaves exactly as today. Nothing here is specific to one project.

---

## 2. Why

The project lex.ui was reviewed against moved onto it without losing a capability, and its UI code shrank 14%.
Most of what is still raw Reflex repeats one pattern, built by hand each time:

- **Four near-identical per-tool stores, about 2,460 lines:** a person's working data in process memory, idle
  expiry, a lock so one operation runs at a time, staged files, downloads checked against their owner, and
  clean-up at sign-out.
- **Run engines in 24 files:** a review step; an idempotency key so a confirmed write runs once; units with a
  Stop between them; an outcome kept so the page can show it after a reload; and a check for a run cut short by
  a restart.

Each copy differs in small ways. As lex.ui pieces, the pattern becomes one declaration, tested once in lex-app.

---

## 3. Decisions

| # | Question | Decision | Considered |
| --- | --- | --- | --- |
| D1 | Shape | **A workspace, plus options on `@ui.job`.** Existing jobs and states keep working. | A "tool" class bundling state, area and jobs: a new layer above lex.ui. Helpers only: what produced four copies. |
| D2 | Where an area lives | **This backend process's memory (values) and a private directory (files)**, as `ui.private` does today. | Redis or a database: an area would survive a process change, but personal data would outlive the page and need its own expiry and encryption. |
| D3 | Shared read caches | **Out of scope**; a later spec. | |
| D4 | Order | **lex-app plumbing first, then one pilot tool, measured** before any other tool moves. | |
| D5 | Shared table state (the 12 ms per tab) | **A separate lex.ui follow-up**, not part of this. | |

---

## 4. The workspace

### 4.1 Declaring and reaching it

```python
from lex import ui

SYNC = ui.workspace("sync", idle_minutes=30, max_hours=8, max_mb=200)


class SyncState(ui.State):
    @ui.action
    def choose(self, plan_id):
        area = self.workspace(SYNC)
        area["plan"] = plans.load(plan_id)
```

- **Declared once per tool, at module level.** The name is unique in the app; a second declaration with the same
  name stops start-up with a message naming both modules.
- **Reached from any lex.ui handler of any state** (`@ui.load`, `@ui.action`, `@ui.job`, `@ui.rows`) with
  `self.workspace(WS)`. Outside a lex.ui handler it raises an error saying where it belongs.
- **One area per (browser tab, signed-in person, workspace).** A tool's pages share it: opening another page in
  the tab does not drop it.
- **Values are plain Python**, read and written like a dict: `area[k] = v`, `area[k]`, `area.get(k, default)`,
  `del area[k]`, `k in area`, `area.clear()`. They never enter Reflex state and are never copied. Each call is
  atomic; an update that spans several calls belongs under a claim (4.4).
- **`area.drop()`** drops the area now, for a tool that is finished with it.

### 4.2 Who sees what

- An area is bound to the signed-in person who first reached it, and only that person reaches it again.
- When another person signs in on the same tab, they get a fresh area. The previous person's areas on that tab
  are dropped when the new person first reaches a workspace on it (signing out drops them at once), or, when
  one of their operations holds a claim, as soon as it ends.

### 4.3 When an area is dropped

- After its idle time, when nothing read or wrote it. The lex.ui clock that sweeps `ui.private` values sweeps
  areas too.
- At its maximum age.
- When its person signs out. lex-app's sign-out already calls `private.forget(person)`; that call drops the
  person's areas too.
- When the process holds too much. Area values count toward `LEX_UI_PRIVATE_MB_PER_USER` together with the
  person's `ui.private` values, and the person's least recently used values and areas go first.
- On `area.drop()`.
- **Never while an operation holds a claim on it.** The drop waits until the claim is released.

Reading an area after it was dropped raises the same plain refusal `ui.private` gives ("This is no longer
available: it is kept only for a while. Start again.").

### 4.4 One operation at a time

```python
with area.claim("write", wait=5):
    ...
```

- Claims with the same name exclude each other in the area; claims with different names do not.
- If the claim is still held by another operation after `wait` seconds (default `0`), the call raises a plain
  refusal: "Another operation is running in this tab. Try again when it has finished." There is no queue.
- `scope="user"` makes the claim exclude the same name in every area of this workspace that belongs to the
  person, across their tabs, in this process.
- The operation already holding a claim may claim it again (a helper the job calls), without waiting on itself.
- A claim pins the area: it is not dropped while the claim is held.

### 4.5 Staged files

```python
handle = area.stage_file("plan.zip", upload)
```

- `stage_file(name, data)` takes bytes, a binary file object (read in chunks), or an iterator of bytes. It
  returns a `ui.StagedFile` handle with the file's name, size and when it was staged.
- Files go under `LEX_UI_WORKSPACE_DIR`, in a directory per process and area, created with mode `0700`. The
  root and each process's folder must be real directories (not links) owned by the server's user; anything else
  is refused. They are
  never placed in Reflex's upload folder, which Reflex serves to anyone. The default is
  `<system temp dir>/lex-ui-workspace-<uid>`.
- `area.files` lists the area's files. `area.file(handle_or_name)` opens one for reading (binary).
  `area.remove_file(handle_or_name)` deletes it. A name never carries path parts: `"../x"` is refused.
- **`max_mb` bounds the area's staged bytes.** A file that would take the area past it is refused in plain words:
  "This file would take the working area over its limit of 200 MB."
- **Files are deleted with their area.** A process's folder is kept alive by a lock file it holds. At start-up,
  lex-app removes only the folders whose lock nobody holds; for a folder without a lock file it falls back to
  the same process ids and liveness check (`runs.BOOT`, `runs.alive`) that lex.ui already uses to clear the marks
  of runs whose process ended.

### 4.6 Downloads

```python
return ui.download(file=handle)
```

- `ui.download` gains `file=`, a staged file's handle. The `url=` and `data=` forms are unchanged.
- lex-app mounts a backend route for staged files the way it mounts its sign-in routes (an `api_transformer`).
  The browser gets a link carrying a random id. The link is valid until the area is dropped, or for 15 minutes
  after it was issued, whichever comes first.
- The route reads lex-app's session cookie and serves the file only to the area's person. For anyone else, and
  for an expired or unknown link, it answers 404 and gives nothing away.
- **The file is streamed in chunks**, with `Content-Disposition: attachment` and `Cache-Control: no-store`.
  Archives of hundreds of megabytes never pass through the websocket or sit whole in memory.

### 4.7 One process

An area lives in the memory and disk of the backend process the tab's websocket reached. Reflex runs one backend
process when no Redis is configured, and `2 × CPU count + 1` when one is.

With several processes, a reload that reaches another process finds the area gone (the plain refusal of 4.3) and
cannot stop a job still running in the first. That is the same as `ui.private` today. A staged file's download
link is held in the process that staged it too: a download request that reaches another process gets the plain 404.

When a workspace is declared and Reflex's worker count (`reflex.utils.processes.get_num_workers()`) is above
one, lex-app logs one warning at start-up naming this condition. It does not fail.

---

## 5. The fuller `@ui.job`

```python
@ui.job(
    workspace=SYNC,
    claim="write",
    one_at_a_time="user",
    confirm=ui.review(
        "Send the plan",
        summary="plan_summary",
        acknowledge=["I checked the amounts"],
        snapshot=True,
    ),
    on_end="after_send",
)
def send(self, reviewed):
    done = 0
    try:
        for unit in reviewed.units:
            outside.send(unit, key=reviewed.key_for(unit))
            done += 1
            yield ui.progress(done / len(reviewed.units), f"{done} of {len(reviewed.units)} sent")
    except ui.Stopped:
        self.workspace(SYNC)["not_sent"] = reviewed.units[done:]
        return "Stopped. The rest was not sent."
```

Every option is optional. A job that uses none of them behaves exactly as today: one run per tab and set of
arguments, a repeat ignored, `limit=` counting runs per process.

### 5.1 `workspace=WS`

- The job's area is pinned while it runs, so it is not dropped mid-run.
- `self.workspace(WS)` in the body is the same area.
- What the job writes there survives a Stop, a failure and a reload: area values are not Reflex state, so lex.ui's
  "throw away a stopped or failed job's changes" does not touch them.

### 5.2 `claim=`, `one_at_a_time=`, `wait=`

- `claim="write"` makes each start take that claim in the area (4.4); it requires `workspace=`.
- Jobs and handlers that name the same claim exclude each other, for example a read pass and the write.
- `one_at_a_time` is the claim's scope: `"tab"` (default) or `"user"`, the person across their tabs.
- `wait=` seconds, default `0`.
- A start that still finds the claim taken after the wait is refused in plain words that name what is running:
  "Send the plan is running in another of your tabs. Try again when it has finished."
- Declaring `claim=` without `workspace=` stops start-up.

### 5.3 `confirm=ui.review(...)`

`ui.review(title, summary="method", acknowledge=[...], type_word=None, snapshot=False)`

`summary=` takes the name of a method of the job's own state, underscore-named so that it is no handler and
the browser cannot call it (`"_plan_summary"`; inside the class body the class does not exist yet), or a plain
function; a handler is refused. `on_end=` takes the name of a method of the job's own state, or a handler of
another state.

**Opening the review**
- Every `ui.button` that runs the job opens RFDS's dialog for it. A button that also has its own `confirm=` text
  stops start-up.
- When the dialog opens, the summary handler runs on the server, as a lex.ui load of its state. It returns the
  facts to show: a list of `ui.fact(label, value)`, the same facts record pages show. With `snapshot=True` it
  returns `ui.summary(*facts, value=...)` instead.
- The dialog shows the facts, then a tick box for each `acknowledge` line, then a field for `type_word` when one
  is given. Confirm is enabled once every box is ticked and the word matches. The server checks the same again
  when Confirm arrives.

**The one-time key**
- Opening the dialog issues a one-time key: random, held in this process, bound to the tab, the person, the job
  and its arguments. It is valid for 15 minutes, or until the person cancels the dialog.
- **Confirm** sends the key. The job starts only with a valid, unused key. The key is checked before anything is
  taken and spent when the run starts; a start refused after Confirm and before that (busy, `limit=`, the area
  gone, a form's problem) ends the review: its key and snapshot are dropped, and the person reviews again. So a
  confirmed review runs the job at most once.
- **A second press with the same key** is ignored without a message.
- **A stale, foreign or forged key** is refused in plain words: "This review is no longer current. Open it
  again."
- **The job cannot be started without a key**, even by an event sent straight to the server. That is what a
  button's `confirm=` question cannot guarantee.

**`snapshot=True`**
- The summary's `value` is held in the area under the key and passed to the job as `reviewed=`, so what the
  person reviewed is exactly what runs.
- It requires `workspace=`. Declaring it without one stops start-up.

### 5.4 Stop between units

- **What stops a job is unchanged:** `ui.cancel(job)`, its Stop button, or `stop_on_leave=True`. The stop takes
  effect at the body's next `yield ui.progress(...)` or `self.progress(...)` call, so a unit in flight always
  completes.
- **New:** at that point the body gets `ui.Stopped` raised into it. `ui.Stopped` subclasses `GeneratorExit`, so
  `except Exception` does not swallow it, and code catching `GeneratorExit` keeps working.
- The body may catch it, record what it did not reach, then return or re-raise. Either way the run ends as
  stopped.
- A body that yields again after a stop fails, with the error "the job went on after it was stopped".

### 5.5 The recorded outcome

**What is recorded**
- With `workspace=`, every end is recorded in the area, under the job: done, failed or stopped.
- Each record holds the status, a plain message, the failure's incident reference and when the run ended (UTC):
  - **message:** for a stopped run, the job's returned text; for a done run, the job's first returned toast,
    else "Done."; for a failure, lex.ui's standard words;
  - **incident reference:** the one already shown to the person and written to the log line. The log still holds
    only the type when `LEX_UI_LOG_ERROR_TEXT=false`.

**Showing it**
- `ui.outcome(Job)` puts the latest outcome on a page: a status badge, the message, and the reference when there
  is one.
- It reaches the page the way lex.ui tables send their rows, outside the state Reflex stores
  (`data.RowsNotStored`), so a personal message is not written to Redis.
- `ui.outcome` of a job declared without `workspace=` stops start-up. Such a job keeps today's `ui.failed` and
  `ui.running`.

**`on_end="method"`**
- It runs after a done, failed or stopped end, as a lex.ui action of its state, with the outcome as its argument.
- It replaces a tool's hand-made outcome memory and the hidden trigger that started its follow-up.

### 5.6 Re-attach after a reload

A reload keeps the tab's token, so a running job's progress, its Stop button and its outcome reappear on the
reopened page. This works today; the tests in 6 pin it. With several processes, see 4.7.

### 5.7 A run cut short by a restart

- Today lex.ui clears the marks of a run whose process is gone, on the next page open (`runs.sweep`, using
  `runs.BOOT` and `runs.alive`). The marks are non-personal and live in the state.
- New: when that clearing finds a run of a job declared with `workspace=`, `ui.outcome` shows "This run was
  interrupted when the server restarted." The area went with the process, so these standard words are kept
  with the marks in the state; they hold nothing personal. No tool code is needed.
- `on_end` does not run for it: no process saw the end.
- A tool with durable records of its own, such as a process table, keeps reconciling those itself.

---

## 6. Tests

All in lex-app, following the lex-testing workflow: cluster 1, the next free letters in its allocation, scenarios
from 1.1131. Each behaviour is driven through its public entry point, the way a project reaches it.

**First: the harness must fail, not hang.** In `ui.testing.Harness`, a handler that passes on an event the
harness's registry lacks makes Reflex's event processor raise `KeyError: No registered handler found for event`.
That kills its queue task, and the waiting test blocks forever. Every await on the processor gets a timeout, and
an exception in its task fails the test with that exception. The new job tests pass events on, so this comes
first.

**Workspace**
- Declaring it, and the duplicate-name stop.
- Reaching it from each handler kind, and the error outside one.
- Another person on the same tab.
- Each way an area is dropped, and never while a claim is held.
- Claims: tab and user scope, wait, re-entry, the refusal's words.
- Staged files: the three input kinds, `max_mb`, names with path parts, deletion with the area, the start-up
  sweep of a dead process's directory.
- The download route over HTTP: the owner gets the bytes, and another person, an expired link and an unknown id
  get 404.
- The one-process warning.

**`@ui.job` options**
- Pinning.
- Claim refusals, including a read job and a write job sharing a claim.
- Review: facts, ticks and typed word checked on the server; a key used once; a second press ignored; stale and
  forged keys refused; a start without a key refused; the snapshot passed as `reviewed`.
- `ui.Stopped` caught and re-raised, and a yield after a stop.
- The outcome for done, failed and stopped, and `on_end` for each.
- The restart notice.
- The start-up stops for bad combinations: `claim=` or `snapshot=True` without `workspace=`, and a button
  `confirm=` on a reviewed job.

**Two tests against a real server** (no browser, nothing on the GPU):
- The download test runs against a real uvicorn server process: downloading a 300 MB staged file raises the
  server's memory by less than 50 MB.
- The reload is simulated by re-hydrating the same tab token: a running job's progress, its Stop button, and
  then its outcome reappear.

**Docs**
- `LEX_UI_WORKSPACE_DIR` is a new setting. It goes into lex-app-docs' environment-variable reference before this
  merges, or lex-app's docs gate fails.
- The lex.ui docs site (#916) gains pages for the workspace and the job options.

---

## 7. The pilot

The reviewed project's sync tool: it reads a plan from an outside system, shows it for review, and writes it
back in units, with Stop between them and a process table of past runs.

- **Today:** 4,357 UI code lines. It was 4,231 before the move to lex.ui: its store and its write run are still
  built by hand.
- **Moves onto the new pieces:**
  - its store (427 lines) and its write-run state (186) become `ui.workspace` and `@ui.job`;
  - its hand-made outcome memory and hidden trigger become the recorded outcome and `on_end`;
  - its plan-version check becomes `snapshot=True`;
  - its "not sent" record becomes `except ui.Stopped`.
- **Stays as it is:** its logic without UI (3,093 lines), its process-table reconciliation, its wording,
  idempotency keys and guards.
- **Must stay green:** its two test files (332 and 131 tests). They may be re-pinned only where they reach into
  the store's internals. The project's core suite must still end as main does.

## 8. How we judge it

- **Code:** at least 25% fewer UI code lines for the pilot (4,357 → 3,270 or less), counted without blank lines,
  comments and docstrings, as before. The lines added to lex-app are reported next to it, so the net figure is
  honest.
- **Speed and memory:** server work per new tab, and memory per person with a staged 300 MB file, no worse than
  today, measured with the same benches.
- **If the pilot misses either bar,** we stop and rethink before the other three stores move. Which of them moves
  next is decided after the measurement.

---

## 9. Out of scope

- Shared read caches (a later spec).
- Keeping areas across processes, or across a restart.
- Queueing a start behind a running operation.
- Resumable or partial downloads.
- A page-leave hook for lex.ui pages (a separate gap).
- The other three stores, until the pilot is measured.

## 10. Delivery

- **lex-app:** branch `feat/reflex-ui-workspace`, built on top of #917's head. Its PR targets `lex-app-v2`, never
  #917's branch, so merging #917 cannot strand it. Until #917 merges, its diff also shows #917's commits.
- **Docs:** the lex.ui docs site pages on #916's site; the new setting upstream in lex-app-docs.
- **The pilot:** a branch of the reviewed project, from its lex.ui refactor branch, pinned to the new lex-app
  commit.
