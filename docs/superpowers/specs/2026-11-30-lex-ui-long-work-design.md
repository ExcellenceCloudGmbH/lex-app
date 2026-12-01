# lex.ui family E — long work — design

**Date:** 2026-11-29
**Status:** Built 2026-11-30 (section 4 records the refinements). Decided by the controller under the goal "make your own
decisions"; the implementer refines against the code
and records every change here and in the roadmap's decision log.
**Builds on:** families A-D; `@ui.job`, `ui.workspace`, `ui.download(file=)`.

## 1. Purpose

Work over many rows runs one row at a time with each row's status visible and failed rows retryable; a part of a page
can stay current while it is watched; an export is prepared and then downloaded — all without hand-written polling,
sequence counters or download state.

## 2. Decisions

### E-1 — A queue over rows

`@ui.queue(rows=State.files, workspace=WS)` on `def read_one(self, row) -> str | ui.Refuse | None`: lex.ui runs the
function for each row in order on the jobs pool, one at a time per tab, with Stop between rows (`ui.Stopped`), and
keeps each row's status (Waiting, Running, Done, Failed with its words, Stopped) outside the stored state.
`ui.queue_table(State.read_one, columns=[...])` shows the rows with a status column, the progress ("3 of 12") and
Stop; failed rows have Retry, and Retry all failed. The queue's end is recorded as an outcome when it has a workspace.

### E-2 — A live part

`ui.section(..., load=State.read, live=5)` runs the section's load again every 5 seconds while the section is on screen
and the tab is visible, with a "Pause updates" switch; `live=` also on `ui.table`. A failed refresh keeps the last data
and shows the failure line (family A). `@ui.load` may `return ui.follow(State.job)` to show a job already running
elsewhere (a run started by another tab or a schedule) until it ends.

### E-3 — Prepare, then download

`ui.export("Signed documents", about="All signed PDFs in one ZIP.", prepare=State.build_zip)` where `build_zip` is a
`@ui.job(workspace=WS)` that ends with `return ui.download(file=area.stage_file(...))`. The card shows Prepare; while it
runs, its progress; then Download (the staged file, owner-only) and "Prepare again"; a failure in words. The card's
state is the job's outcome and the staged file — no flags.

## 3. Tests and docs

Cluster 1, next free letters. Docs: long-running-work/jobs.md (queue, follow), long-running-work/tools.md (export),
show-your-data (live).

## 4. Refinements made while building (Q1-Q12, L1-L7, X1-X5)

Built in batches 1gt (E-1, 1.1320-1.1326), 1gu (E-2, 1.1327-1.1332), 1gv (E-3, 1.1333-1.1336); family C follow-ups
F1-F3 in batch 1gs (tables spec section 5).

### E-1 — the queue

- **Q1 A queue is a job.** `@ui.queue` builds a `@ui.job` (`queues._body`): the jobs pool, `requires=`,
  `workspace=` (pinned while it runs, the end recorded as an outcome), `stop_on_leave=`, `exclusive=`, `on_end=`.
  `latest=`, `confirm=`, `claim=` and `limit=` are not offered: one run per tab is the queue's own rule.
- **Q2 The rows.** `rows=` is the `@ui.rows` handler's name on the queue's state, or another state's handler. They are
  read as the person through the rows handler (its own `requires=`), from a copy taken under the tab's lock, when a
  run starts (`inv.on_loop(queues.read(...))`) and when the table appears with no run going (`QueueView.open`).
- **Q3 Keys and size.** `key=` names the field ("id"); a row without it, or two rows with one key, fail the run (logged,
  with a reference). More than 1,000 rows are refused in words ("Narrow them down first.").
- **Q4 One row's ending.** A sentence or `None` is Done (the sentence is the row's result); `ui.Refuse` raised or
  returned is Failed with its words; any other exception is Failed with "Something went wrong. Reference: ..." --
  classified and logged as every lex.ui failure, its text never shown. A return of another type fails the whole run
  (a programming error). A generator function, or a function not taking exactly `row`, is refused at declaration.
- **Q5 Where the statuses live.** In this process's memory per (tab, queue key) and bound to the person (another
  person on the tab gets the rows afresh, Waiting); at most 2,000 entries, oldest first out. `QueueView`
  (`RowsNotStored`) holds what the browser shows -- the key, status, words and the table's own fields only -- never
  stored; a reconnect reads it again from memory (`restore`).
- **Q6 One run per tab.** The queue's job claims its run under one key whatever it was asked (`handlers.job`:
  `claimed_as = "queue"`), so Start or Retry pressed while it runs is ignored as a repeat.
- **Q7 Which rows.** The job takes `only`: `""` every row (Start); `"rest"` every row not done -- Failed, Stopped or
  still Waiting -- shown as "Retry all failed" (no stopped rows) or "Continue" (after a stop); `"row:<key>"` one
  Failed row, checked on the server ("This row has not failed: there is nothing to retry." otherwise). The targets
  become Waiting; the other rows keep their status.
- **Q8 Stop and the end.** A yield before and after each row: Stop takes effect there, the row in hand finishes, the
  targets not reached are Stopped and the run says "Stopped after N of M." The end says "M of M done." (success)
  or "D of M done, F failed." (warning) -- the outcome's words with a workspace.
- **Q9 A bare button.** `ui.button("Read all", Reader.read_one)` sends `""`: Reflex would otherwise hand the click's
  event to `only` (`vocab.Button.click`).
- **Q10 Showing it.** Each row's change hands on `QueueView.load(key)`; the job's end does too, also after a stop or a
  failure (`handlers.job`, `follow_up`), so the last statuses always reach the page.
- **Q11 The table.** `ui.queue_table(queue, columns=, start=, empty=)`: the count "N of M done", a "F failed" lozenge,
  Start (`start=` words), Stop while running, Retry all failed / Continue, a progress bar while running, then a table
  drawn from RFDS's cells as a row's details are (columns, Status lozenge, Result words, Retry on a failed row). No
  search, filters, sorting or paging (at most 1,000 rows); columns are values only (no `show=`, `open=` or status
  column). Built tables register the queue's fields (`queueparts._TABLES`); only a registered queue is read.
- **Q12** A queue's rows are found by its class and name: two modules may not declare the same one.

### E-2 — live parts and follow

- **L1 `live=`.** Whole seconds from 2 to 3600. A section needs `load=`; a table only over `@ui.rows` (a model table
  refuses it, as the family C options).
- **L2 The ticker.** `pages/live.py` `Ticker`: a fragment with one hook (`useEffect` + `setInterval`), drawing
  nothing; it sends its event only while `document.visibilityState` is "visible", the part's element is on screen
  (its bounding box) and it is not paused. The server still decides everything else.
- **L3 A section's refresh.** `State.ui_refresh(load, asked=False)`: only a load a live part registered when built
  (`handlers._LIVE`); not while paused (Try again sends `asked=True`) nor while its last read goes;
  `handlers.rerun` starts a load of the page the tab shows as Try again does (permissions and rules asked again),
  any other as its mount does. A refresh (`_ui_refreshing`) resets nothing, leaves `ui_loaded` as it is, keeps the
  last failure line until it ends, and a success clears it. The loaded content then shows the switch and the line.
- **L4 Pausing.** A section's pause is `State.ui_paused` (load ids, cleared by a new visit); a table's is its state's
  `live_paused` (cleared when the table opens again).
- **L5 A table's refresh.** The `LiveRows` mixin, only on live tables: `live_refresh(asked=False)` reads as `reread`
  does but without RFDS's loading state; a failure goes to `live_error` (shown with Try again above the table) and
  the rows stay -- RFDS's `error` would replace them.
- **L6 `ui.follow`.** The job wrapper tells `follow.py` when a run starts, reports and ends, per person, job and tab,
  in this process. A load returning `ui.follow(State.job)` follows only when such a run goes in another tab: the
  tab's own marks (`ui_running`, `ui_progress`, `ui_progress_message`) show it, so every view of the job does; Stop
  here reaches it (`ui_cancel`). lex-app's frame has one ticker (2 s, paused while nothing is followed) sending
  `ui_follow_tick`; when the run has ended the marks go and the load that followed runs again as a refresh. Only the
  same person's runs; a tab running the job itself keeps its own marks. A run outside lex.ui (a schedule's own
  process) is not seen: "elsewhere" means another tab of this server process.
- **L7** `ui.follow` returned by an action or a job is a programming error (classified, with a reference).

### E-3 — the export card

- **X1** `ui.export(title, prepare=, about=, visible=)`: `prepare=` is a `@ui.job(workspace=)`, refused otherwise; the
  job is recorded as prepared (`handlers._PREPARED`) at declaration.
- **X2** That job's `ui.download(file=)` is held back as it ends and kept with its outcome (`workspace.Ending.file`;
  `results.Download.file` carries the handle): the file waits on the card, never sent unasked.
- **X3** The card is the job's running mark, its latest ending and the staged file: running -> the form's progress
  part (bar and Stop); done with a file -> "<name> is ready (<size> bytes)." with Download and Prepare again; ended
  otherwise -> its words (failed: danger; stopped, interrupted: warning) and Prepare again; no ending -> Prepare.
  An RFDS card, its title, `about=` as a hint line.
- **X4** `OutcomeView.load` leaves the file out when it is no longer staged (removed, or gone with its area);
  `OutcomeView.download(key)` -- only for a prepared job -- issues a fresh owner-only link at the press, or says "The
  file is no longer there. Prepare it again."
- **X5** An export job's `on_end` ending carries `file` (`{name, size}`) too.

### Review rulings (batch 1gw, 1.1337-1.1346)

- **R1 (I-1) Piled ticks stay one refresh.** `handlers.rerun` returns nothing while the load's id is already in
  `_ui_refreshing` (asked, not begun): a second tick no longer finds the id gone and starts a full load (reset and
  skeleton). `ui_open` clears `_ui_refreshing`, `_ui_following` and `ui_following` on a new visit, so a refresh that
  never began cannot make the next visit's first load a refresh, and a follow does not outlive its page (minor 7).
  A refresh never calls the frame's `opened()`.
- **R2 (I-2) Few hand-ons.** A row being run hands nothing on (its Running shows with the next update); done rows
  hand `QueueView.load` on at most once per 0.5 s (`queues.SHOW_EVERY`); the run's end hands it on always, so the last
  statuses arrive. Each row still yields (progress), so Stop takes effect between rows.
- **R3 (M3)** A queue table's `requires=` is kept per queue and page route; `QueueView.open` asks the requirements of
  the page the tab shows, and on a page lex.ui did not build it for, every page's together.
- **R4 (M4)** A run that breaks off (a failure) marks its row in hand Failed ("The run failed on this row.") and the
  rows it did not reach Stopped, in a `finally` (`queues.ended`).
- **R5 (M5)** `queues.put` keeps an entry whose run is going: a table's late read never replaces the run's rows.
- **R6 (M6)** After a run (and for a table's read) each row keeps only its key and its tables' fields; whole rows
  are kept only while a run needs them.
- **R7 (M8)** The kept filters' person digest is Django's `salted_hmac("lex.ui.remember", user id)` (SHA-256, keyed
  with the server's secret).
- **R8 (M9)** Tested: the 1,000-row refusal, two rows of one key, a wrong return type, `rows=Other.handler`, a mixin
  queue, the two-module refusal, a fresh link per Download, another person's run from bob's own tab; 1gu's Covers.
- **R9 (M10)** `ui.queue_table`'s docstring has an example; `@ui.queue` refuses `latest=`, `limit=`, `claim=` and
  `confirm=` in lex.ui's words; the progress part a form and an export card share is `forms.job_progress` (the old
  private name stays as an alias).

### Final cross-family review rulings (batch 1gy 1.1351-1.1354, 1gw 1.1338/1.1339/1.1341 extended)

- **F1 (I-2) A follow leaves no marks.** Before `ui_open` forgets what the tab followed, each followed key this tab
  does not run itself is unmarked (`follow.leave_all`: `ui_running`, `ui_progress`, `ui_progress_message`), so a
  leave no longer waits for a run the tab never ran (`leave._job_running` saw a phantom run).
- **F2 (I-4) Running is shown.** The row about to run is marked Running before each update the run sends (the
  start's and every throttled one), so a row that takes long is seen Running; a run that breaks off fails only
  its row in hand (`queues.ended(in_hand=)`), a row marked ahead is Stopped.
- **F3 (M3) A queue table asks.** `ui.queue_table(confirm=)` -- a question or `ui.confirm(...)` -- asks before Start,
  Continue, Retry all failed and each row's Retry; Start passes `""` (every row) as its value. "Retry all failed"
  runs only the failed rows (`only="failed"`); Continue keeps running every row not done. `@ui.queue(confirm=)`'s
  refusal points at `ui.queue_table(..., confirm=...)`.
- **F4 (M10) Bounded, row by row.** A queue row's function returning anything but a sentence, `ui.Refuse` or
  `None` fails that row with a reference (logged); the others go on. The `queues.TABS` eviction never drops an
  entry whose run is going (when every entry is running, none is dropped).
- **F5 (review) A queue from a mixin works on its own**: two states taking one mixin's queue, with no table built,
  each keep their rows under their own key (1.1354).

### Final review, fix batch B7 (batch 1hu, 1.1511-1.1519; 2026-12-01)

- **B7-1 (S3-3) A follow's mark is its own.** A follow places one running mark of its own (`follow.FOLLOWED`, the
  `""` a job without arguments marks) beside the tab's own runs' marks, and removes that one -- always -- when the
  follow ends (a tick that finds the run ended or this tab running the job, a new visit). A run of this tab keeps
  its marks and its progress. Before, `_show` replaced the list with `[""]` and a follow dropped because the tab ran
  the job itself left that mark for ever, with the page's leave reset waiting on it (D1).
- **B7-2 (S3-4) A `stop_on_leave` run is claimed per visit.** Its claim is its call and the visit it started in
  (`handlers._claimed_as(..., visit)`, read under the tab's lock), so a start in a new visit runs while the last
  visit's run stops at its next yield -- never ignored as a repeat. Two presses in one visit are still a repeat.
- **B7-3 (S3-5, S3-DC2) A calculation's run view is a live part.** It follows the run from the browser (pages spec
  6.20): `live.ticker(State.ui_refresh(<open's id>), 2 s)` while the run goes, the tab visible; no job, no pool
  thread. The calculation state has no `follow` handler any more.
- **B7-4 (S3-6) A queue's rows stay process-local; a reconnect never runs them twice.** *Ruling:* the statuses stay
  in the memory of the process running the queue (keeping them where every process sees them would put each row's
  fields -- personal data -- into Redis, and every row's write through it; more than the risk is worth). What every
  process sees is the tab's stored running mark: while it is on, `ui.queue_table` draws no Start, Continue, Retry
  all failed or row Retry, and the job wrapper refuses a queue's start ("Send one is running. Its rows show here
  when it has finished.", a toast only), so a reconnect to another process can show every row Waiting but can never
  run them again. A run in a process that died is cleared by the sweep at the next page open (the heartbeat). This
  also refuses a start in a tab that follows (`ui.follow`) the person's run of the queue in another tab.
  `warn_if_many_processes` now warns for queues and for review/dialog/confirmation keys too, naming each.
- **B7-5 (S3-9) A run's queue entry is made running under the lock** (`queues.put(run=True)`); a target refusal
  still ends it.
- **B7-6 (S3-8) Process memory leaves with the clock.** The heartbeat's clock drops a tab's lines nobody wrote to for
  an hour (`runs.sweep_lines`) and queue rows no table or run used for an hour (`queues.sweep`, never a running
  run's); `private.forget(owner)` (sign-out) drops the person's queue rows; all queues' rows together are bounded
  at `queues.MAX_MB` (200), the oldest idle first.
- **B7-7 (S4-9) Model table and grid classes are named by a digest of what they are** (`data._state_for`: sha256 of
  the cache key, filters keyed by `stable()`, grid columns by `repr(stable(c))`), never a process counter.
- **B7-8 (S3-10) A step's merge writes all or none.** `workcopy.merge` copies every value and checks every private
  value's size (`private.check_room`) before writing any field, and puts back what it wrote if a later field
  fails; `private.put` refuses a value too big before dropping the field's last value.
- **B7-9 (round 1, S3-11) A leave's reset waits for every write.** A job's working copy of another state
  (`self.state(Other)`, `context._draft_of`) is recorded on the tab (`ui.State._ui_drafting`, once per copy, released
  at the job's wind-up); `leave._job_running` counts it, so `Other`'s reset waits for the job's end. When the job's
  end sends an `on_end` and its own state's reset waits, the state is held (`_ui_holding`) and the follow-ups end with
  `State.ui_after_job(name)`, which resets it after `on_end` wrote. `leave.after_job(state)` now resets every waiting
  state nothing holds any more. A hold whose `ui_after_job` never arrives (the tab closed) keeps that state stored
  until the tab is used again -- as a state a job still runs for.
- **B7-10 (round 1, I-1) A follow is marked once per visit.** `follow.start` places its mark only when the job is not
  followed already, so a reconnect or Try again re-running the following load adds none.
- **B7-11 (round 1, m-1) One `stop_on_leave` run of a job per tab.** A start in a new visit asks the last visits'
  runs to stop and waits for them (`handlers._older_visits_stopped`, polled), up to `STOPPING_WAIT_SECONDS` (10);
  then it is refused: "{job} is still stopping on the page you left. Try again in a moment."
