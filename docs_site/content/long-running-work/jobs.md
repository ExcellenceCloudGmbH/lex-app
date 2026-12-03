---
title: "Work that takes a while"
description: "A handler for work that takes a while, which reports its progress and can be cancelled."
api:
  - "@ui.job"
  - "ui.lines"
  - "@ui.queue"
  - "ui.queue_table"
  - "ui.follow"
  - "ui.job_progress"
---

`@ui.job` marks a handler for work that takes longer than a click should: an export, a
recalculation, a walk over many records. The user keeps working while it runs; the job reports its
progress and can be cancelled.

## A job with progress

This job walks the sample commitments, a third of a second each, and keeps a count and the largest
amount it has seen. Each `yield ui.progress(...)` reports how far it is.

```python exec
import time

from lex import ui
from docs_site.sandbox.models import Commitment


class Tally(ui.State):
    checked: int = 0
    largest: int = 0

    @ui.job
    def walk(self):
        self.checked = 0
        self.largest = 0
        rows = self.api.list(Commitment, ordering="signed_on")[:10]
        for done, row in enumerate(rows, start=1):
            time.sleep(0.3)
            self.checked = done
            self.largest = max(self.largest, row["amount"])
            yield ui.progress(done / len(rows), f"{done} of {len(rows)} commitments")
        return ui.toast("All commitments checked.", tone="success")
```

```python
import time

from lex import ui
from myproject.models import Commitment


class Tally(ui.State):
    checked: int = 0
    largest: int = 0

    @ui.job
    def walk(self):
        self.checked = 0
        self.largest = 0
        rows = self.api.list(Commitment, ordering="signed_on")[:10]
        for done, row in enumerate(rows, start=1):
            time.sleep(0.3)
            self.checked = done
            self.largest = max(self.largest, row["amount"])
            yield ui.progress(done / len(rows), f"{done} of {len(rows)} commitments")
        return ui.toast("All commitments checked.", tone="success")
```

```python demo
ui.section(
    "Commitments",
    ui.fact("Checked", Tally.checked, kind="number"),
    ui.fact("Largest", Tally.largest, kind="number"),
    ui.text(ui.progress_of(Tally.walk)["message"], visible=ui.running(Tally.walk)),
    ui.button("Start", Tally.walk),
    ui.button("Cancel", ui.cancel(Tally.walk), visible=ui.running(Tally.walk)),
)
```

Click **Start**: the count goes up at each step. Click **Start** again while it runs and nothing
happens - the job is already running. Click **Cancel** and it stops at its next `yield`.

## How it runs

- The body works on a **copy** of the state. What it changed is written to the state at each
  `yield` and at the end, so the page shows the job's progress as it goes. After a `yield`, the
  copy also has what the user changed meanwhile.
- **One run at a time** per browser tab and set of arguments: starting the same job again while it
  runs is ignored. The same job with other arguments runs alongside it.
- **`yield ui.progress(fraction, message)`** reports progress: a fraction from 0 to 1 and a
  sentence. A job can also yield or return a `ui.toast`, `ui.goto`, `ui.download` or
  `ui.refresh`, as an [action](/let-people-act/clicks#what-it-returns) can.
- **Cancelling** takes effect at the job's next `yield`: what it changed since the last `yield` is
  discarded, and its `finally` blocks run. With `@ui.job(stop_on_leave=True)`, leaving the page
  stops it the same way. Such a job started again in the new visit - the same page at another
  address, `?run=2` after `?run=1` - is a run of that visit, never taken for a repeat of the run
  that stops: it waits for the last visit's run to reach its next `yield` and stop, then starts.
  While it waits the job shows as running and its progress says "Waiting for the last run to
  stop". One run of the job goes per tab. A run that does not stop within 10 seconds - a body that does
  not `yield` for longer - has the new start refused: "Watch is still stopping on the page you
  left. Try again in a moment." Yield often in a `stop_on_leave` job.
- **When it ends**, done or stopped, the tables over its state's `@ui.rows` handlers read again. If it
  fails, the user is told, as for an action, and the tables are left as they are; what it wrote to the
  state at earlier `yield`s stays.
- **Leaving the page while it runs**: the page's states are reset to their defaults once nothing writes
  them any more - after the job's end for its own state and for every state it writes through
  `self.state(Other)`, and after its `on_end` when it has one.
- **`requires=`** works as on an action: the job runs only if the user is granted it, and it
  allows direct database queries.
- **`self.progress(fraction, message)`** reports progress without a `yield`, from the body or a
  library's callback: see [Progress from a library](/long-running-work/jobs#progress-from-a-library).
- **`limit=`** caps how many runs go at once: see [At most a few at once](/long-running-work/jobs#at-most-a-few-at-once).

## Progress from a library

Many libraries report their progress through a function you pass them, often from a thread of
their own. Pass them `self.progress`: it takes the same fraction and sentence as
`ui.progress(...)`, and the page shows them as if the job had yielded them.

```python exec
def largest_of(rows, on_progress):
    """Stands in for a library that reports through a callback."""
    largest = 0
    for done, row in enumerate(rows, start=1):
        time.sleep(0.3)
        largest = max(largest, row["amount"])
        on_progress(done / len(rows), f"{done} of {len(rows)} commitments")
    return largest


class Largest(ui.State):
    largest: int = 0

    @ui.job
    def find(self):
        rows = self.api.list(Commitment, ordering="signed_on")[:10]
        self.largest = largest_of(rows, on_progress=self.progress)
```

```python
def largest_of(rows, on_progress):
    """Stands in for a library that reports through a callback."""
    largest = 0
    for done, row in enumerate(rows, start=1):
        time.sleep(0.3)
        largest = max(largest, row["amount"])
        on_progress(done / len(rows), f"{done} of {len(rows)} commitments")
    return largest


class Largest(ui.State):
    largest: int = 0

    @ui.job
    def find(self):
        rows = self.api.list(Commitment, ordering="signed_on")[:10]
        self.largest = largest_of(rows, on_progress=self.progress)
```

```python demo
ui.section(
    "Largest commitment",
    ui.fact("Largest", Largest.largest, kind="number"),
    ui.text(ui.progress_of(Largest.find)["message"], visible=ui.running(Largest.find)),
    ui.button("Find", Largest.find),
    ui.button("Cancel", ui.cancel(Largest.find), visible=ui.running(Largest.find)),
)
```

Click **Find**: the message counts up while the library works, though the job never yields.
Click **Cancel** while it runs and the library stops at its next report.

- `self.progress` never waits: it returns at once, so a library that reports on every row is not
  slowed down. The page gets the latest report, at most four a second, and always the last one.
- `self.progress` writes only the progress. The job's other fields are written at its next
  `yield` or when it ends, never from the library's thread.
- After a cancel, or when the user leaves a page with `stop_on_leave=True`, the next call to
  `self.progress` raises [`ui.Stopped`](/long-running-work/job-options#ui-stopped-stopping-between-units) in the
  thread that made it - what the job's next `yield` would raise - so the library stops. It is a
  `GeneratorExit`, so `except Exception` lets it through; catch `ui.Stopped` to record what was not reached.
  A job that ends with it was stopped, not failed.
- In an action or a load, `self.progress` raises an error saying it belongs in a `@ui.job`. Called
  after the job has ended - a library that kept the callback - it raises an error saying the job
  has ended.

## At most a few at once

`@ui.job(limit=2)` lets at most two runs of the job go at once, for all users together, in each
server process: for work that is expensive for another system.

```python
@ui.job(limit=2)
def export(self, region):
    ...
```

A press beyond the limit is refused at once, not queued: "Export is running 2 times. Try again
when one has finished." (with `limit=1`, "Export is running. Try again when it has finished."), as a
toast and in `ui.failed`, also for a form's job, since it is about the press and not about what
was entered. Nothing else on the page changes; for a form's job no field gets a message and the
last result stays. The job is named as its button says it: the words of the first `ui.button`
that runs it ("Export to CSV is running 2 times."), else as a form's submit button is
named, so `export` reads "Export".

- The runs are counted per job, in each server process, from the start of a run to its end,
  however it ends. One user may hold every place. With several backend workers, each allows that
  many.
- `limit=` is a whole number, 1 or more; anything else is refused when the state is defined.

```md alert info
There is no live demo of `limit=`: on this site it would count the runs of every visitor at
once.
```

## One at a time on a page

`@ui.job(exclusive=True)` (or `@ui.action(exclusive=True)`) makes a run the only one on its page. While it goes,
every other button and menu entry of the page that runs an action or a job is greyed, and says why when pointed
at: "Send statements is running. Try again when it has finished." - the job named as its button says it, in
the words every busy refusal uses (`limit=`, a claim). A press sent anyway is
refused on the server in the same words, as a toast. After a second, a line under the page's header says so too.

A job named by what it does, not by a button, says so with `words=`: `@ui.job(exclusive=True, words="Sending the
statements")` makes the hold, the greyed buttons, the line under the header, its refusals (`limit=` and a claim too)
and its bar while it has said nothing say "Sending the statements is running.", whichever button started it -- and raw
code reading the hold (`ui.hold.words`, `ui.hold.shown`) reads the same words. `@ui.action(words=)` names an
exclusive action the same way. They are a short phrase on one line (at most 120 characters), checked where written.

```python exec
class Statements(ui.State):
    sent: int = 0

    @ui.job(exclusive=True)
    def send_all(self):
        rows = self.api.list(Commitment, ordering="signed_on")[:6]
        for done, row in enumerate(rows, start=1):
            time.sleep(0.5)
            self.sent = done
            yield ui.progress(done / len(rows), f"{done} of {len(rows)} statements")
        return ui.lines(ui.line(f"{len(rows)} statements sent.", tone="success"),
                        ui.line("One investor has no address on file.", tone="warning"))

    @ui.action
    def recount(self):
        self.sent = 0
```

```python
class Statements(ui.State):
    sent: int = 0

    @ui.job(exclusive=True)
    def send_all(self):
        rows = self.api.list(Commitment, ordering="signed_on")[:6]
        for done, row in enumerate(rows, start=1):
            time.sleep(0.5)
            self.sent = done
            yield ui.progress(done / len(rows), f"{done} of {len(rows)} statements")
        return ui.lines(ui.line(f"{len(rows)} statements sent.", tone="success"),
                        ui.line("One investor has no address on file.", tone="warning"))

    @ui.action
    def recount(self):
        self.sent = 0
```

```python demo
ui.section(
    "Statements",
    ui.fact("Sent", Statements.sent, kind="number"),
    ui.button("Send statements", Statements.send_all),
    ui.button("Reset the count", Statements.recount),
)
```

Click **Send statements**, then point at **Reset the count**: it waits, and says for what. When the job ends, its
two lines are said: this site's pages are raw Reflex pages holding the example with `ui.embed`, which lex.ui cannot
place lines on, so they come as two toasts. On a `@ui.page`, they appear at the top of the section.

- The hold is per tab and per page: the tab's other pages, the tables, loads and links stay usable, and **Stop**
  still stops the job. Pressing the running job's own button again is ignored, as a repeat always is.
- A page holding no `exclusive=True` handler is built as before.

```md alert warning
`exclusive=True` guards the page, for the person in front of it: it keeps a second write from starting beside
the first in that tab. It is not what keeps your data whole - another tab, another person or a script is not
held by it. That is `claim=` and `one_at_a_time="user"`
([job options](/long-running-work/job-options#claim-one-at-a-time-and-wait)), which the server holds across tabs,
or your own checks in the handler.
```

## Only the newest run

`@ui.job(latest=True)` is for work that is started again as the person changes their mind - a preview, a search.
Starting it again in the tab, with any values, stops the run going at its next `yield` (as **Stop** does) and
discards everything it would still write: its fields, its toast, its lines, its recorded outcome. Only the newest
run writes. Without it, starting a job again with the same values while it runs is ignored.

```python exec
class Preview(ui.State):
    shown: str = ""
    lines_done: int = 0

    @ui.job(latest=True)
    def build(self, region: str):
        self.shown = ""
        rows = self.api.list(Commitment, ordering="signed_on")[:6]
        for done, row in enumerate(rows, start=1):
            time.sleep(0.4)
            self.lines_done = done
            yield ui.progress(done / len(rows), f"{region}: {done} of {len(rows)}")
        self.shown = f"Preview of {region} ready: {len(rows)} commitments."
```

```python
class Preview(ui.State):
    shown: str = ""
    lines_done: int = 0

    @ui.job(latest=True)
    def build(self, region: str):
        self.shown = ""
        rows = self.api.list(Commitment, ordering="signed_on")[:6]
        for done, row in enumerate(rows, start=1):
            time.sleep(0.4)
            self.lines_done = done
            yield ui.progress(done / len(rows), f"{region}: {done} of {len(rows)}")
        self.shown = f"Preview of {region} ready: {len(rows)} commitments."
```

```python demo
ui.section(
    "Preview",
    ui.text(Preview.shown),
    ui.text(ui.progress_of(Preview.build)["message"], visible=ui.running(Preview.build)),
    ui.button("Preview North", Preview.build, "North"),
    ui.button("Preview South", Preview.build, "South"),
)
```

Click **Preview North**, then **Preview South** before it ends: the North run stops at its next step and only the
South preview is shown.

- A body that never yields and never calls `self.progress` cannot be stopped early; it runs to its end, and what
  it would write is discarded.
- `latest=True` is refused with `exclusive=True`, `limit=1` or `claim=`: each keeps the newer run from starting
  while the older holds its place, so it could never take over.

## Many rows, one at a time

Some work is a list of separate pieces - read each uploaded file, send each letter, check each record - where
each piece can succeed or fail on its own, and the person wants to see which ones are done, which failed and why,
and try the failed ones again. Mark the function for one row with `@ui.queue`, and show its rows with
`ui.queue_table`:

```python exec
import time

from lex import ui
from docs_site.sandbox.models import Commitment, Investor


class Checks(ui.State):
    @ui.rows
    def commitments(self):
        names = {one["id"]: one["name"] for one in self.api.all(Investor)}
        return [{"id": row["id"], "investor": names[row["investor"]], "amount": row["amount"]}
                for row in self.api.list(Commitment, ordering="signed_on")[:6]]

    @ui.queue(rows="commitments")
    def check_one(self, row):
        time.sleep(0.6)                              # the work for one row
        if row["amount"] > 60_000_000:
            raise ui.Refuse("Above the single-commitment limit.")
        return "Checked"
```

```python
import time

from lex import ui
from myproject.models import Commitment, Investor


class Checks(ui.State):
    @ui.rows
    def commitments(self):
        names = {one["id"]: one["name"] for one in self.api.all(Investor)}
        return [{"id": row["id"], "investor": names[row["investor"]], "amount": row["amount"]}
                for row in self.api.list(Commitment, ordering="signed_on")[:6]]

    @ui.queue(rows="commitments")
    def check_one(self, row):
        time.sleep(0.6)                              # the work for one row
        if row["amount"] > 60_000_000:
            raise ui.Refuse("Above the single-commitment limit.")
        return "Checked"
```

```python demo
ui.section(
    "Commitments to check",
    ui.queue_table(Checks.check_one, columns=["investor", ui.column("amount", kind="number")], start="Check all"),
)
```

Click **Check all**: the rows go from Waiting to Running to Done, one after the other, and the large ones fail
with their reason. **Stop** ends the run after the row in hand; the rows it did not reach say Stopped, and
**Continue** runs every row not done. A failed row has its own **Retry**; **Retry all failed** runs the failed
rows again, and only those.

A queue that changes something asks first: `ui.queue_table(Letters.send_one, columns=["name"],
confirm="Send every letter?")` asks before **Start**, **Continue** and each **Retry**, as a button's
[`confirm=`](/let-people-act/steps-and-confirmations) does; `confirm=ui.confirm(..., acknowledge=[...])` adds boxes
the server counts.

- The function takes `row`, the row as the rows handler gave it, and returns the row's result in words (or
  `None`). `ui.Refuse("...")`, raised or returned, fails the row with that sentence; any other failure - returning
  something that is not a sentence included - is logged with a reference and the row says "Something went wrong.
  Reference: ...". The other rows go on.
- `rows=` names the `@ui.rows` handler - its name on the queue's state, or another state's handler
  (`rows=Uploads.files`). The rows are read when a run starts, as the person; `key=` names the field that tells
  them apart (`"id"` by default).
- The queue is a [job](#how-it-runs): it runs on the jobs pool, as the person, and one run goes per tab at a time -
  a press while it runs is ignored, and `latest=`, `limit=`, `claim=` and `confirm=` are refused (its table's
  `confirm=` asks instead). The page hears about the rows at most twice a second, and always at the end; the row
  about to run is marked Running before each of those updates, so a row that takes long is seen Running.
  `workspace=`, `stop_on_leave=`, `exclusive=` and `on_end=` are a job's; with `workspace=`, the run's end is
  recorded as an [outcome](/long-running-work/job-options) and `ui.outcome(Checks.check_one)` shows it.
- Each row's status is kept in the server's memory for the tab and the person, never in the stored state; the
  rows reach the browser with the table's columns only. A queue runs at most 1,000 rows at a time. Rows no table
  read and no run touched for an hour leave memory, and a person's rows leave when they sign out (a run's rows
  stay while it goes).
- **Several backend processes.** The rows' statuses are in the memory of the process that runs the queue. When a
  tab's connection comes back to another process (a network blip, with Reflex running several workers), that
  process shows every row Waiting - it cannot see the statuses - but the tab's running mark is stored with the
  state, which every process reads: while it is on, the table offers no **Start**, **Continue** or **Retry**, and
  a start sent anyway is refused ("Send one is running. Its rows show here when it has finished."). No row runs
  twice. Once the run has ended, its rows' last statuses show where the run ran; open the page again to see
  them. lex-app logs a warning at start-up when it runs in several processes and a queue is declared. To see the
  statuses live after a reconnect, route each tab to one process, or run one backend process.

The way out: a `@ui.job` that loops over the rows itself and keeps their statuses in a field, shown by a
`ui.table` over a `@ui.rows` handler that reads it.

## Progress where the page places it

A job's button, a form's submit and an export card show its progress. A job that another handler starts - a load
that hands on (`return State.prepare`), a field's `on_change=`, a job that hands on to the next one - has no such
place: `ui.job_progress(State.job)` puts its bar where the page wants it. A job that only watches other work
(runs going on elsewhere) has nothing of the person's to stop: `ui.job_progress(State.watch, stop=False)` draws its
bar without Stop.

```python exec
import time

from lex import ui


class Morning(ui.State):
    ready: str = ""

    @ui.action
    def start_day(self):
        self.ready = ""
        return Morning.prepare                       # the job goes on after this action

    @ui.job
    def prepare(self):
        parts = ["prices", "positions", "limits", "reports"]
        for done, part in enumerate(parts, start=1):
            time.sleep(0.5)
            yield ui.progress(done / len(parts), f"Reading {part} ({done} of {len(parts)})")
        self.ready = "Everything is ready for today."
```

```python
import time

from lex import ui


class Morning(ui.State):
    ready: str = ""

    @ui.action
    def start_day(self):
        self.ready = ""
        return Morning.prepare                       # the job goes on after this action

    @ui.job
    def prepare(self):
        parts = ["prices", "positions", "limits", "reports"]
        for done, part in enumerate(parts, start=1):
            time.sleep(0.5)
            yield ui.progress(done / len(parts), f"Reading {part} ({done} of {len(parts)})")
        self.ready = "Everything is ready for today."
```

```python demo
ui.section(
    "Today",
    ui.job_progress(Morning.prepare, label="Preparing the day"),
    ui.text(Morning.ready),
    ui.button("Start the day", Morning.start_day),
)
```

In a page whose load hands on, the load returns the job the same way:

```python
@ui.load
def open(self):
    ...                                          # read what the page shows first
    return Morning.prepare                       # then prepare the rest, in the background
```

Click **Start the day**: the action hands on to the job, and the bar follows it - the job's message, and **Stop**.

- **The tab's own run.** The bar shows this tab's run of the job, as its button would: reload the page while the job
  goes and the bar is there again; another tab of the same person does not show it (its page can, with
  [`ui.follow`](#a-run-going-in-another-tab)). **Stop** asks only this tab's run to stop, at its next `yield`.
- `label=` is what the bar says until the job says something, and the job **Stop** names; "Working" without it.
- **Stop** is offered only for a job that can stop: one that yields, or calls `self.progress`.
- The part is one per job. Inside `ui.each` or a table's rows it stops the page when it is built - there, show
  each item's run with `ui.status("Running", visible=ui.running(State.job, item["id"]))`. It takes a `@ui.job`
  only; a `@ui.queue` shows its rows in `ui.queue_table`.

When not to use it: a job that has its own button or form already shows its progress there. The way out:
`ui.running`, `ui.progress_of` and `ui.cancel` in components of your own ([In the page](#in-the-page)).

## A run going in another tab

A person who starts a long export in one tab and opens the same page in another should see it running there too.
The page's load returns `ui.follow(State.job)`:

```python
class Exports(ui.State):
    @ui.job
    def build(self):
        ...

    @ui.load
    def open(self):
        ...                                          # read what the page shows
        return ui.follow(Exports.build)
```

When the person has a run of `Exports.build` going in another tab, this page shows it as its own: the job's
button spins, a form's progress bar moves, `ui.running(Exports.build)` is true, and **Stop** stops it. lex-app's
frame asks every two seconds while the tab is visible; when the run has ended, the page stops following it and its
load runs again, so it shows what the run produced. With no such run, `ui.follow` does nothing. Only the person's
own runs in this server process are followed - never another person's. Starting the job in this tab too while it
is followed is a run of this tab, shown beside the followed one; once both have ended nothing stays marked running.
A followed run is marked once, however often the load runs again in the visit (a reconnect, Try again).

## Saying how it went

`return ui.lines(ui.line("3 reminders sent.", tone="success"), ui.line("2 had no address.", tone="warning"))` -
or `yield` it as a step - says how a run went, a sentence each, in a tone: info, success, warning or error.

- Lines that are all success are one toast.
- Any other lines are shown in the page: at the top of the section holding the button that ran the handler,
  under the page's header for its `actions=`, under a form for its submit. `ui.lines_of(State.handler)` shows
  them anywhere else on a `@ui.page`. When the page the tab shows has no place for the handler - a table's row
  action, a handler run from another page, a part in a raw Reflex page (`ui.embed`) or a `@ui.dashboard`, whose
  page lex.ui does not know - each line is a toast in its own tone: no line is lost.
- They replace the handler's lines before them, and leave with its next run and with a new visit. They reach the
  browser and are never stored with the state: their text is held in the memory of the backend process that ran
  the handler, and only which handlers have lines is stored. A reconnect to another backend process can drop older
  lines from the page; a clear always arrives. A tab's lines nobody wrote to for an hour leave that memory.

For what happened to each item of a run, one line each in a dialog, return
[`ui.results`](/long-running-work/job-options#what-happened-to-each-item-ui-results).

## In the page

| In a page | What it is |
| --- | --- |
| `ui.running(Tally.walk)` | true while the job runs |
| `ui.progress_of(Tally.walk)` | `{"fraction": ..., "message": ...}`, as last yielded |
| `ui.cancel(Tally.walk)` | the event a Cancel button sends |
| `ui.failed(Tally.walk)` | the message of its last failure, or empty |
| `ui.job_progress(Tally.walk)` | its bar, message and Stop, as a part ([above](#progress-where-the-page-places-it)) |

## When not to use it

- **Work that ends in about a second**: an [`@ui.action`](/let-people-act/clicks).
- **Many rows, each worked on and retried on its own**: a [`@ui.queue`](#many-rows-one-at-a-time) with
  `ui.queue_table`.
- **A model's calculation, whose run, log and files are recorded to come back to**: a
  [calculation page](/long-running-work/calculations).
- **Work that must stop when Stop is pressed, written without a `yield`**: a body that neither yields, nor returns
  a generator method's run (`return self._steps()`), nor calls `self.progress` (itself or in a method of its state
  it calls) cannot be stopped, and shows no Stop. Looping over a generator method (`for chunk in self._chunks():`)
  is not yielding: the loop runs as plain Python. Yield as it goes.

## The way out to raw Reflex

- A raw page shows a job's progress and Stop with `ui.embed(...)` of the part holding its button, or with
  `ui.running`, `ui.progress_of` and `ui.cancel` in components of its own ([In the page](#in-the-page)).
- A raw component starts a job with `on_click=State.job`; to ask first, or to open a reviewed job's review, with
  [`ui.asks(State.job, ...)`](/make-it-your-app/your-own-reflex#raw-components-open-lex-ui-s-dialogs).
- A background handler of your own is `@ui.custom(background=True)` on a `ui.State`: Reflex's background event, as
  Reflex documents it, with none of a job's working copy, progress, Stop or failure message
  ([Raw handlers](/make-it-your-app/your-own-reflex#raw-handlers)).
